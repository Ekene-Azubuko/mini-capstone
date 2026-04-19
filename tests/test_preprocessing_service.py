from types import SimpleNamespace

from app.models.enums import SplitType
from app.services.preprocessing_service import PreprocessingService


def test_tiny_dataset_split_rebalance_keeps_train_val_and_test_nonempty() -> None:
    service = PreprocessingService(None)
    recordings = [SimpleNamespace(split=SplitType.TRAIN.value) for _ in range(5)]
    counts = {
        SplitType.TRAIN.value: 5,
        SplitType.VAL.value: 0,
        SplitType.TEST.value: 0,
    }

    result = service._ensure_minimum_split_coverage(recordings, counts)

    assert result[SplitType.TRAIN.value] == 3
    assert result[SplitType.VAL.value] == 1
    assert result[SplitType.TEST.value] == 1
