from app.utils.text import normalize_transcript


def test_normalize_transcript() -> None:
    assert normalize_transcript(" Hello, WORLD!! ") == "hello world"
