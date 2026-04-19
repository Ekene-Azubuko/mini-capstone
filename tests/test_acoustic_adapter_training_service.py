import json
from pathlib import Path
from types import SimpleNamespace

from app.models.enums import AdapterKind
from app.services import acoustic_adapter_training_service as adapter_module
from app.services.acoustic_adapter_training_service import AcousticAdapterTrainingService


class _FakeParameter:
    def __init__(self, size: int, requires_grad: bool = True) -> None:
        self._size = size
        self.requires_grad = requires_grad

    def numel(self) -> int:
        return self._size

    def requires_grad_(self, value: bool):
        self.requires_grad = value
        return self


class _FakeModel:
    def __init__(self) -> None:
        self.cfg = SimpleNamespace(optim=SimpleNamespace(lr=0.0))
        self.base_parameters = [_FakeParameter(10), _FakeParameter(20)]
        self.adapter_parameters: list[_FakeParameter] = []
        self.replaced = False
        self.enabled_adapter = None
        self.trainer = None
        self.train_config = None
        self.val_config = None
        self.device = None
        self.eval_called = False

    def to(self, device):
        self.device = str(device)
        return self

    def eval(self):
        self.eval_called = True
        return self

    def parameters(self):
        return [*self.base_parameters, *self.adapter_parameters]

    def named_parameters(self):
        yield "encoder.weight", self.base_parameters[0]
        yield "decoder.weight", self.base_parameters[1]
        for index, parameter in enumerate(self.adapter_parameters):
            yield f"encoder.adapter_layer.{index}.weight", parameter

    def replace_adapter_compatible_modules(self, update_config: bool, verbose: bool) -> None:
        self.replaced = (update_config, verbose)

    def add_adapter(self, name: str, cfg) -> None:
        self.adapter_name = name
        self.adapter_cfg = cfg
        self.adapter_parameters = [_FakeParameter(7), _FakeParameter(11)]

    def set_enabled_adapters(self, name: str, enabled: bool) -> None:
        self.enabled_adapter = (name, enabled)

    def set_trainer(self, trainer) -> None:
        self.trainer = trainer

    def setup_training_data(self, train_data_config) -> None:
        self.train_config = train_data_config

    def setup_validation_data(self, val_data_config) -> None:
        self.val_config = val_data_config

    def save_adapters(self, path: str) -> None:
        Path(path).write_text("fake adapter weights", encoding="utf-8")


class _FakeASRModel:
    last_model = None
    last_name = None

    @classmethod
    def from_pretrained(cls, model_name: str):
        cls.last_name = model_name
        cls.last_model = _FakeModel()
        return cls.last_model


class _FakeTrainer:
    last_init = None
    fit_calls = 0

    def __init__(self, **kwargs) -> None:
        _FakeTrainer.last_init = kwargs

    def fit(self, model) -> None:
        _FakeTrainer.fit_calls += 1


class _FakeLinearAdapterConfig:
    def __init__(self, in_features: int, dim: int, dropout: float) -> None:
        self.in_features = in_features
        self.dim = dim
        self.dropout = dropout


class _FakeOmegaConf:
    @staticmethod
    def structured(config):
        return config

    @staticmethod
    def set_struct(config, value: bool) -> None:
        config.struct = value


def _write_plan(tmp_path: Path, *, execution_state: str) -> Path:
    artifact_dir = tmp_path / "artifact"
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(
        json.dumps(
            {
                "backend": "nemo_ctc_finetune",
                "strategy": AdapterKind.NEMO_LINEAR_ADAPTER.value,
                "execution_state": execution_state,
                "base_model_name": "stt_en_conformer_ctc_small",
                "adapter_version": "adapter-test",
                "adapter": {
                    "kind": AdapterKind.NEMO_LINEAR_ADAPTER.value,
                    "name": "encoder:adapter_test",
                    "module_name": "encoder",
                    "weights_uri": str(artifact_dir / "adapter_weights.pt"),
                },
                "manifests": {
                    "train": "/tmp/train.jsonl",
                    "val": "/tmp/val.jsonl",
                    "test": "/tmp/test.jsonl",
                },
                "output": {
                    "artifact_dir": str(artifact_dir),
                    "adapter_weights_uri": str(artifact_dir / "adapter_weights.pt"),
                },
                "hyperparameters": {
                    "batch_size": 2,
                    "max_epochs": 1,
                    "learning_rate": 0.0003,
                    "num_workers": 1,
                    "pin_memory": False,
                    "trim_silence": False,
                    "adapter_dim": 16,
                    "adapter_dropout": 0.1,
                },
            }
        ),
        encoding="utf-8",
    )
    return plan_path


def test_execute_adapter_training_plan_skips_when_not_ready(tmp_path: Path) -> None:
    plan_path = _write_plan(tmp_path, execution_state="blocked_waiting_for_more_data")

    service = AcousticAdapterTrainingService()
    result = service.execute_training_plan(str(plan_path))

    assert result.status == "skipped"
    assert result.adapter_weights_uri is None
    assert result.adapter_name == "encoder:adapter_test"
    assert Path(result.report_uri).exists()


def test_execute_adapter_training_plan_runs_nemo_adapter_runtime(
    monkeypatch,
    tmp_path: Path,
) -> None:
    plan_path = _write_plan(tmp_path, execution_state="ready_for_runtime_training")
    _FakeTrainer.fit_calls = 0
    monkeypatch.setattr(adapter_module, "ASRModel", _FakeASRModel)
    monkeypatch.setattr(adapter_module, "Trainer", _FakeTrainer)
    monkeypatch.setattr(adapter_module, "LinearAdapterConfig", _FakeLinearAdapterConfig)
    monkeypatch.setattr(adapter_module, "OmegaConf", _FakeOmegaConf)
    monkeypatch.setattr(adapter_module, "open_dict", None)

    service = AcousticAdapterTrainingService()
    result = service.execute_training_plan(str(plan_path))

    model = _FakeASRModel.last_model
    assert result.status == "completed"
    assert result.adapter_name == "encoder:adapter_test"
    assert result.adapter_weights_uri is not None
    assert Path(result.adapter_weights_uri).exists()
    assert result.trainable_parameter_count == 18
    assert result.artifact_size_bytes == Path(result.adapter_weights_uri).stat().st_size
    assert _FakeASRModel.last_name == "stt_en_conformer_ctc_small"
    assert _FakeTrainer.fit_calls == 1
    assert model.replaced == (True, True)
    assert model.enabled_adapter == ("encoder:adapter_test", True)
    assert model.train_config["manifest_filepath"] == "/tmp/train.jsonl"
    assert model.val_config["manifest_filepath"] == "/tmp/val.jsonl"
    assert model.cfg.optim.lr == 0.0003
    assert all(parameter.requires_grad is False for parameter in model.base_parameters)
    assert all(parameter.requires_grad is True for parameter in model.adapter_parameters)
