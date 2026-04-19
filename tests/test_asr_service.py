from pathlib import Path

from app.services import asr_service as asr_module
from app.services.asr_service import BaseASRService


class _FakeHypothesis:
    def __init__(self, text: str) -> None:
        self.text = text

    def __str__(self) -> str:
        return f"Hypothesis(score=0.1, text={self.text!r})"


class _FakeRestoredModel:
    def __init__(self) -> None:
        self.device = None
        self.eval_called = False

    def to(self, device):
        self.device = str(device)
        return self

    def eval(self):
        self.eval_called = True
        return self

    def transcribe(self, audio):
        return [f"restored:{Path(audio[0]).name}"]


class _FakeAdapterModel(_FakeRestoredModel):
    def __init__(self) -> None:
        super().__init__()
        self.replaced = False
        self.loaded_adapter = None
        self.enabled_adapter = None

    def replace_adapter_compatible_modules(self, update_config: bool, verbose: bool) -> None:
        self.replaced = (update_config, verbose)

    def load_adapters(self, path: str, map_location: str) -> None:
        self.loaded_adapter = (path, map_location)

    def set_enabled_adapters(self, name: str, enabled: bool) -> None:
        self.enabled_adapter = (name, enabled)

    def transcribe(self, audio):
        return [f"adapter:{Path(audio[0]).name}"]


class _FakeASRModel:
    restored_paths: list[str] = []
    pretrained_names: list[str] = []
    last_pretrained_model = None

    @classmethod
    def restore_from(cls, restore_path: str):
        cls.restored_paths.append(restore_path)
        return _FakeRestoredModel()

    @classmethod
    def from_pretrained(cls, model_name: str):
        cls.pretrained_names.append(model_name)
        cls.last_pretrained_model = _FakeAdapterModel()
        return cls.last_pretrained_model


class _FakeHypothesisModel(_FakeRestoredModel):
    def transcribe(self, audio):
        return [_FakeHypothesis(f"plain text for {Path(audio[0]).name}")]


class _FakeHypothesisASRModel(_FakeASRModel):
    @classmethod
    def from_pretrained(cls, model_name: str):
        cls.pretrained_names.append(model_name)
        cls.last_pretrained_model = _FakeHypothesisModel()
        return cls.last_pretrained_model


def test_transcribe_one_extracts_hypothesis_text(monkeypatch) -> None:
    _FakeHypothesisASRModel.pretrained_names = []
    monkeypatch.setattr(asr_module, "ASRModel", _FakeHypothesisASRModel)

    service = BaseASRService()

    transcript = service.transcribe_one("sample.wav")

    assert transcript == "plain text for sample.wav"


def test_transcribe_one_with_adapter_loads_adapter_weights(monkeypatch, tmp_path: Path) -> None:
    weights = tmp_path / "adapter_weights.pt"
    weights.write_text("placeholder", encoding="utf-8")
    _FakeASRModel.pretrained_names = []
    monkeypatch.setattr(asr_module, "ASRModel", _FakeASRModel)

    service = BaseASRService()

    transcript = service.transcribe_one_with_adapter(
        "sample.wav",
        str(weights),
        "encoder:adapter_test",
    )

    model = _FakeASRModel.last_pretrained_model
    assert transcript == "adapter:sample.wav"
    assert _FakeASRModel.pretrained_names == ["stt_en_conformer_ctc_small"]
    assert model.replaced == (True, True)
    assert model.loaded_adapter == (str(weights), "cpu")
    assert model.enabled_adapter == ("encoder:adapter_test", True)
