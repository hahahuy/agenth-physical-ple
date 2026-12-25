"""Fast unit smoke tests for submission/ harness integrity."""

from pathlib import Path


def test_submission_manifest_exists() -> None:
    root = Path(__file__).resolve().parent.parent
    manifest = (root / "submission.yaml").read_text(encoding="utf-8")
    assert "model_api: google-cloud/" in manifest
    assert "serve:" in manifest
