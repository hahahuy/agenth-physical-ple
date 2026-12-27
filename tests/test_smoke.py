"""Fast unit tests for submission/ harness manifest, config, and syntax hygiene."""

from __future__ import annotations

import ast
import os
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class TestSubmissionBaseA(unittest.TestCase):
    def test_submission_manifest_fields(self) -> None:
        manifest = (ROOT / "submission.yaml").read_text(encoding="utf-8")
        self.assertIn("name: agenth-physical", manifest)
        self.assertIn("model_api: google-cloud/", manifest)
        self.assertIn("serve:", manifest)
        self.assertIn('COMPACT_AT_TOKENS: "150000"', manifest)
        for flag in (
            "PLE_ENABLE_RECON",
            "PLE_ENABLE_VISION_GUARD",
            "PLE_ENABLE_PROBE",
            "PLE_ENABLE_ROLLBACK",
            "PLE_ENABLE_EOR_AUDIT",
            "PLE_ENABLE_PHASED_EFFORT",
        ):
            self.assertIn(flag, manifest)

    def test_python_files_parse_cleanly(self) -> None:
        for py_file in (ROOT / "serve.py", ROOT / "taskbridge.py", ROOT / "harness" / "config.py"):
            src = py_file.read_text(encoding="utf-8")
            ast.parse(src, filename=str(py_file))

    def test_harness_config_from_env(self) -> None:
        import sys
        sys.path.insert(0, str(ROOT))
        from harness.config import HarnessConfig

        with mock.patch.dict(
            os.environ,
            {
                "MODEL_NAME": "gemini-helium",
                "REASONING_EFFORT": "xhigh",
                "COMPACT_AT_TOKENS": "150000",
                "PLE_ENABLE_RECON": "1",
                "PLE_ENABLE_PROBE": "true",
            },
            clear=False,
        ):
            cfg = HarnessConfig.from_env()
            self.assertEqual(cfg.model_name, "gemini-helium")
            self.assertEqual(cfg.compact_at_tokens, 150000)
            self.assertTrue(cfg.enable_recon)
            self.assertTrue(cfg.enable_probe)
            self.assertFalse(cfg.enable_eor_audit)


if __name__ == "__main__":
    unittest.main()
