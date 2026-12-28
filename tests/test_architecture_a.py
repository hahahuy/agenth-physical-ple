"""Comprehensive offline unit tests for Base Architecture A (Stages M1, M2, M3)."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.auditor import parse_audit_verdict, should_run_auditor
from harness.compactor import CreationTimeOffloader
from harness.effort import PhasedEffortController, downgrade_effort_on_error
from harness.guards import ThrashBreaker, check_anti_stub_write
from harness.probe import PROBE_CONTAINER_SCRIPT, ProbeReport, run_deterministic_probe
from harness.recon import (
    RECON_CONTAINER_SCRIPT,
    extract_deliverable_hints,
    format_manifest,
    run_phase0_recon,
)
from harness.vision import ReadDeduplicator, check_binary_read_guard


class TestStage1M1ReconAndVision(unittest.TestCase):
    def test_extract_deliverable_hints(self) -> None:
        instr = (
            "Produce /filesystem/final_batch4__structural_task5/output/submission.zip "
            "and verify /app/files/dc_model/output/solution.py as well as model.ifc."
        )
        hints = extract_deliverable_hints(instr)
        self.assertIn("/filesystem/final_batch4__structural_task5/output/submission.zip", hints)
        self.assertIn("/app/files/dc_model/output/solution.py", hints)

    def test_recon_container_script_runs_and_classifies_authority(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "AHJ_Plan_Check_Letter.pdf").write_bytes(b"%PDF-1.4\n")
            (root / "Addendum_02.docx").write_bytes(b"PK\x03\x04")
            (root / "archive").mkdir()
            (root / "archive" / "Preliminary_Rev0.pdf").write_bytes(b"%PDF-1.4\n")
            snap = root / "_snap.json"

            proc = subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap)],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertEqual(data["file_count"], 3)
            self.assertTrue(snap.is_file())
            tags = {Path(f["path"]).name: f["authority_tag"] for f in data["files"]}
            self.assertEqual(tags["AHJ_Plan_Check_Letter.pdf"], "AHJ_LETTER")
            self.assertEqual(tags["Addendum_02.docx"], "ADDENDUM")
            self.assertEqual(tags["Preliminary_Rev0.pdf"], "SUPERSEDED_OR_ARCHIVE")

            manifest = format_manifest(data, "Deliver /app/output/submission.zip", mcp_names=["apps"])
            self.assertIn("AHJ_LETTER", manifest)
            self.assertIn("Local MCP servers active: apps", manifest)

    def test_async_recon_and_probe_execute_via_real_bash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "RFI_01.txt").write_text("Use ASCE 7-22\n", encoding="utf-8")

            class LocalBashSession:
                workdir = str(root)
                logs: list[str] = []

                async def write_file(self, path: str, content: str, append: bool = False) -> int:
                    p = Path(path)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    mode = "a" if append else "w"
                    with open(p, mode, encoding="utf-8") as fh:
                        fh.write(content)
                    return len(content)

                async def exec(self, command: str, timeout_sec: int = 60) -> dict:
                    r = subprocess.run(
                        ["/bin/bash", "-c", command],
                        cwd=self.workdir,
                        capture_output=True,
                        text=True,
                        timeout=timeout_sec,
                    )
                    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

                async def log(self, msg: str) -> None:
                    self.logs.append(msg)

            sess = LocalBashSession()
            manifest, data = asyncio.run(
                run_phase0_recon(sess, f"Write {root}/out.py", mcp_names=[])
            )
            self.assertEqual(data["file_count"], 1)
            self.assertIn("RFI_01.txt", manifest)

            (root / "out.py").write_text("x = 1\n", encoding="utf-8")
            rep = asyncio.run(
                run_deterministic_probe(sess, f"Write {root}/out.py", "Delivered out.py cleanly.")
            )
            self.assertTrue(rep.passed, msg=f"Unexpected probe defects: {rep.blocking_defects}")

    def test_vision_binary_guard_and_dedup(self) -> None:
        self.assertIsNotNone(check_binary_read_guard("/app/drawings/E-101.pdf"))
        self.assertIsNotNone(check_binary_read_guard("/app/calc.xlsx"))
        self.assertIsNone(check_binary_read_guard("/app/notes.md"))
        self.assertIsNone(check_binary_read_guard("/app/small.ifc", size_bytes=4096))

        dedup = ReadDeduplicator(max_identical_reads=2)
        blob = b"hello engineering world"
        self.assertIsNone(dedup.check_and_record("/app/a.txt", blob))
        self.assertIsNone(dedup.check_and_record("/app/a.txt", blob))
        msg = dedup.check_and_record("/app/a.txt", blob)
        self.assertIsNotNone(msg)
        self.assertIn("unchanged", msg)
        dedup.invalidate("/app/a.txt")
        self.assertIsNone(dedup.check_and_record("/app/a.txt", blob))


class TestStage2M2ProbeGuardsAuditor(unittest.TestCase):
    def _run_probe(self, root: Path, snap: Path, expected: list[str], final_msg: str) -> dict:
        payload = json.dumps({
            "workdir": str(root),
            "snapshot_path": str(snap),
            "expected_paths": expected,
            "final_message": final_msg,
        })
        proc = subprocess.run(
            [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def _make_xlsx(self, path: Path, sheet_xml: str) -> None:
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    def test_probe_catches_missing_placeholder_corrupt_xlsx_and_py_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Pre-existing starter placeholder never updated
            starter = root / "solution.py"
            starter.write_text("# starter\n", encoding="utf-8")
            snap = root / "_snap.json"
            subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap)],
                check=True,
                capture_output=True,
            )

            # Create bad xlsx with #REF! and uncached formula inside submission.zip
            bad_xlsx = root / "bad.xlsx"
            self._make_xlsx(
                bad_xlsx,
                '<worksheet><sheetData><row r="1">'
                '<c r="A1" t="e"><v>#REF!</v></c>'
                '<c r="A2"><f>SUM(B1:B5)</f></c>'
                "</row></sheetData></worksheet>",
            )
            bad_zip = root / "submission.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.write(bad_xlsx, "calc.xlsx")
                zf.writestr("broken.py", "def bad(:\n  pass\n")

            res = self._run_probe(
                root,
                snap,
                expected=[str(starter), str(bad_zip), str(root / "missing.ifc")],
                final_msg="Summary complete.",
            )
            self.assertFalse(res["passed"])
            joined = "\n".join(res["blocking_defects"])
            self.assertIn("UNMODIFIED_PLACEHOLDER", joined)
            self.assertIn("MISSING_DELIVERABLE", joined)
            self.assertIn("XLSX_FORMULA_ERROR", joined)
            self.assertIn("XLSX_UNCACHED_FORMULAS", joined)
            self.assertIn("PY_SYNTAX_ERROR", joined)

    def test_probe_passes_clean_deliverables(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            snap = root / "_snap.json"
            subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap)],
                check=True,
                capture_output=True,
            )
            sol = root / "solution.py"
            sol.write_text("def solve():\n    return 42\n", encoding="utf-8")
            good_xlsx = root / "calc.xlsx"
            self._make_xlsx(
                good_xlsx,
                '<worksheet><sheetData><row r="1">'
                '<c r="A1"><f>SUM(B1:B5)</f><v>120.5</v></c>'
                "</row></sheetData></worksheet>",
            )
            ifc = root / "model.ifc"
            ifc.write_text("ISO-10303-21;\nDATA;\n#1=IFCPROJECT('id');\nENDSEC;\nEND-ISO-10303-21;\n", encoding="utf-8")

            res = self._run_probe(
                root,
                snap,
                expected=[str(sol), str(good_xlsx), str(ifc)],
                final_msg="Delivered solution.py, calc.xlsx, and model.ifc cleanly.",
            )
            self.assertTrue(res["passed"], msg=f"Unexpected defects: {res['blocking_defects']}")

    def test_anti_stub_guard_and_thrash_breaker(self) -> None:
        self.assertIsNotNone(check_anti_stub_write("/app/report.md", 2000, "TODO: fill later"))
        self.assertIsNotNone(check_anti_stub_write("/app/report.md", 2000, "short"))
        self.assertIsNone(check_anti_stub_write("/app/report.md", 2000, "x" * 500))
        self.assertIsNone(check_anti_stub_write("/app/new.md", None, "short"))

        tb = ThrashBreaker(max_rounds=3, max_identical_reds=2)
        self.assertEqual(tb.should_stop("ERR_A")[0], False)
        stop, why = tb.should_stop("ERR_A")
        self.assertTrue(stop)
        self.assertIn("thrash_breaker", why)

    def test_auditor_gating_and_verdict_parsing(self) -> None:
        ok, why = should_run_auditor("Write /app/hello.txt", True, 1, 3600, max_modified_bytes=12, corpus_file_count=1)
        self.assertFalse(ok)
        self.assertEqual(why, "trivial_instruction")

        # Short launcher prompt pointing to in-container task.md with multi-file corpus MUST run auditor!
        self.assertTrue(
            should_run_auditor("Read /app/files/task.md", True, 1, 1200, max_modified_bytes=2000, corpus_file_count=12)[0]
        )

        long_instr = "A" * 300
        self.assertTrue(should_run_auditor(long_instr, True, 2, 1200)[0])
        self.assertFalse(should_run_auditor(long_instr, False, 2, 1200)[0])
        self.assertFalse(should_run_auditor(long_instr, True, 2, 120)[0])

        self.assertTrue(parse_audit_verdict("**AUDIT_PASS**").passed)
        v = parse_audit_verdict("BLOCKING_DEFECTS:\n1. Footing safety factor 1.2 < 3.0")
        self.assertFalse(v.passed)
        self.assertIn("Footing", v.defects_text)


class TestStage3M3CompactorAndEffort(unittest.TestCase):
    def test_creation_time_offloader(self) -> None:
        written: dict[str, str] = {}

        class FakeSession:
            async def write_file(self, path: str, content: str, append: bool = False) -> int:
                written[path] = content
                return len(content)

        off = CreationTimeOffloader(threshold_chars=100, head_chars=30, tail_chars=20)
        short = asyncio.run(off.maybe_offload(FakeSession(), "short"))
        self.assertEqual(short, "short")
        self.assertEqual(written, {})

        big = "H" * 60 + "M" * 200 + "T" * 60
        out = asyncio.run(off.maybe_offload(FakeSession(), big))
        self.assertIn("/tmp/.ple_obs/obs_001.txt", out)
        self.assertEqual(written["/tmp/.ple_obs/obs_001.txt"], big)

    def test_phased_effort_and_graceful_downgrade(self) -> None:
        changed, nxt = downgrade_effort_on_error(
            {"reasoning_effort": "xhigh"},
            "Thinking level XHIGH is not supported for this model.",
        )
        self.assertTrue(changed)
        self.assertEqual(nxt, {"reasoning_effort": "high"})

        ctrl = PhasedEffortController({"reasoning_effort": "xhigh"}, enabled=True)
        self.assertEqual(ctrl.effort_for_next_call(), {"reasoning_effort": "medium"})
        ctrl.record_turn(["read_file"])
        self.assertEqual(ctrl.effort_for_next_call(), {"reasoning_effort": "medium"})
        ctrl.record_turn(["write_file"])
        self.assertEqual(ctrl.effort_for_next_call(), {"reasoning_effort": "xhigh"})
        self.assertEqual(ctrl.effort_for_next_call(is_summary=True), {"reasoning_effort": "low"})

        ctrl.sync_ceiling({"reasoning_effort": "high"})
        self.assertEqual(ctrl.effort_for_next_call(), {"reasoning_effort": "high"})


if __name__ == "__main__":
    unittest.main()
