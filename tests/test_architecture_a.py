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


class TestArchAv4Upgrades(unittest.TestCase):
    def test_phase0_clause_harvester_and_unread_governing_docs_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i in range(1, 13):
                (root / f"Spec_Section_{i:02d}.md").write_text(
                    f"Section 26 05 {i:02d}\nR-2605-{i:02d}: Conductor ampacity must not exceed 75C rating.\n",
                    encoding="utf-8",
                )
            (root / "AHJ_Plan_Check_01.md").write_text(
                "AHJ Comment: Minimum clearance shall be 1200 mm under IBC 2024.\n",
                encoding="utf-8",
            )
            (root / "Addendum_02.txt").write_text(
                "ADD-02 supersedes Bid Rev 0: Maximum drift ratio must not exceed L/400.\n",
                encoding="utf-8",
            )
            snap = root / "_snap.json"
            c_idx = root / "_corpus_index.md"
            c_docs = root / "_corpus_docs.json"

            proc = subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap), "1", str(c_idx), str(c_docs)],
                capture_output=True, text=True, check=True,
            )
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(data["harvest"]["enabled"])
            self.assertGreaterEqual(data["harvest"]["docs_indexed"], 14)
            self.assertGreaterEqual(data["harvest"]["clauses_found"], 14)
            self.assertTrue(c_idx.is_file())
            self.assertIn("ADD-02", c_idx.read_text(encoding="utf-8"))

            # Deliver a sparse 5-row compliance register WITHOUT reading AHJ/Addendum or corpus index
            reg = root / "compliance_register.csv"
            reg.write_text("id,status\nR1,ok\nR2,ok\nR3,ok\nR4,ok\nR5,ok\n", encoding="utf-8")
            payload = json.dumps({
                "workdir": str(root),
                "snapshot_path": str(snap),
                "corpus_docs_path": str(c_docs),
                "corpus_index_path": str(c_idx),
                "self_verifier_path": str(root / "_no_verifier.py"),
                "expected_paths": [str(reg)],
                "final_message": "Done.",
                "accessed_paths": [],
                "accessed_bash_blob": "",
                "repair_round": 0,
            })
            p1 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r1 = json.loads(p1.stdout.strip().splitlines()[-1])
            joined1 = "\n".join(r1["blocking_defects"])
            self.assertFalse(r1["passed"])
            self.assertIn("UNREAD_GOVERNING_DOCS", joined1)
            self.assertIn("REGISTER_LOW_COVERAGE", joined1)

            # Once corpus index is consulted and register has >= 15 rows, both pass cleanly
            reg.write_text("id,status\n" + "\n".join(f"R{i},ok" for i in range(1, 20)) + "\n", encoding="utf-8")
            payload2 = json.dumps({
                "workdir": str(root),
                "snapshot_path": str(snap),
                "corpus_docs_path": str(c_docs),
                "corpus_index_path": str(c_idx),
                "self_verifier_path": str(root / "_no_verifier.py"),
                "expected_paths": [str(reg)],
                "final_message": "Done with full register.",
                "accessed_paths": [str(c_idx)],
                "accessed_bash_blob": "",
                "repair_round": 0,
            })
            p2 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload2],
                capture_output=True, text=True, check=True,
            )
            r2 = json.loads(p2.stdout.strip().splitlines()[-1])
            self.assertTrue(r2["passed"], msg=f"Unexpected defects: {r2['blocking_defects']}")

    def test_graph_dangling_edge_thin_spec_and_self_verifier_gates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i in range(5):
                (root / f"input_{i}.txt").write_text("project input\n", encoding="utf-8")
            snap = root / "_snap.json"
            subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap), "0"],
                capture_output=True, text=True, check=True,
            )

            # 1. JSON with dangling graph edge endpoint UTILITY
            graph_json = root / "site_graph.json"
            graph_json.write_text(
                json.dumps({"nodes": [{"id": "SUB_1"}, {"id": "BLDG_A"}], "edges": [{"from": "UTILITY", "to": "SUB_1"}]}),
                encoding="utf-8",
            )
            # 2. Thin specification file (< 180 words)
            thin_spec = root / "Division_26_Specifications.md"
            thin_spec.write_text("# Division 26\nShort stub specification.\n", encoding="utf-8")
            # 3. Technical deliverable script without self-verifier
            out_dir = root / "output"
            out_dir.mkdir()
            sol = out_dir / "solution.py"
            sol.write_text("# routing solver\n" + "x = 1\n" * 100, encoding="utf-8")

            verifier = root / "ple_verify_all.py"
            payload = json.dumps({
                "workdir": str(root),
                "snapshot_path": str(snap),
                "corpus_docs_path": str(root / "_missing.json"),
                "corpus_index_path": str(root / "_missing.md"),
                "self_verifier_path": str(verifier),
                "expected_paths": [str(graph_json), str(thin_spec), str(sol)],
                "final_message": "Delivered all files.",
                "repair_round": 0,
            })
            p1 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r1 = json.loads(p1.stdout.strip().splitlines()[-1])
            joined1 = "\n".join(r1["blocking_defects"])
            self.assertFalse(r1["passed"])
            self.assertIn("JSON_GRAPH_DANGLING_EDGE", joined1)
            self.assertIn("UTILITY", joined1)
            self.assertIn("DELIVERABLE_THIN_SPEC", joined1)
            self.assertIn("MISSING_SELF_VERIFICATION", joined1)

            # Failing self-verifier must block
            verifier.write_text("assert False, 'clash_count=19 > 0'\n", encoding="utf-8")
            p2 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r2 = json.loads(p2.stdout.strip().splitlines()[-1])
            self.assertIn("SELF_VERIFIER_FAILED", "\n".join(r2["blocking_defects"]))

            # Fix all 3 -> clean PASS
            graph_json.write_text(
                json.dumps({"nodes": [{"id": "UTILITY"}, {"id": "SUB_1"}], "edges": [{"from": "UTILITY", "to": "SUB_1"}]}),
                encoding="utf-8",
            )
            thin_spec.write_text("# Division 26 Specifications\n" + ("Detailed engineering requirement clause text. " * 45), encoding="utf-8")
            verifier.write_text("print('VERIFY_ALL_PASS')\n", encoding="utf-8")
            p3 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r3 = json.loads(p3.stdout.strip().splitlines()[-1])
            self.assertTrue(r3["passed"], msg=f"Unexpected defects: {r3['blocking_defects']}")

    def test_template_fidelity_stub_guard_on_docx_in_zip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            guides = root / "guides"
            guides.mkdir()
            for i in range(4):
                (root / f"ref_{i}.txt").write_text("ref\n", encoding="utf-8")

            def make_docx(p: Path, body: str) -> None:
                xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    f"<w:body><w:p><w:r><w:t>{body}</w:t></w:r></w:p></w:body></w:document>"
                )
                with zipfile.ZipFile(p, "w") as zf:
                    zf.writestr("word/document.xml", xml)

            src_guide = guides / "26 05 73 POWER SYSTEM STUDIES.docx"
            full_text = "PART 1 GENERAL engineering specification requirement clause detail. " * 140
            make_docx(src_guide, full_text)
            snap = root / "_snap.json"
            subprocess.run(
                [sys.executable, "-c", RECON_CONTAINER_SCRIPT, str(root), str(snap), "0"],
                capture_output=True, text=True, check=True,
            )

            # Stubbed rewrite (220 words vs 980 words starter guide -> ratio 0.22 < 0.35!)
            stub_docx = root / "stub.docx"
            make_docx(stub_docx, "Short rewritten summary section detail clause. " * 36)
            sub_zip = root / "submission.zip"
            with zipfile.ZipFile(sub_zip, "w") as zf:
                zf.write(stub_docx, "specs/26 05 73 POWER SYSTEM STUDIES.docx")

            payload = json.dumps({
                "workdir": str(root),
                "snapshot_path": str(snap),
                "corpus_docs_path": str(root / "_missing.json"),
                "corpus_index_path": str(root / "_missing.md"),
                "self_verifier_path": str(root / "_missing.py"),
                "expected_paths": [str(sub_zip)],
                "final_message": "Delivered specs.",
                "repair_round": 0,
            })
            p1 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r1 = json.loads(p1.stdout.strip().splitlines()[-1])
            self.assertFalse(r1["passed"])
            self.assertIn("TEMPLATE_FIDELITY_STUB", "\n".join(r1["blocking_defects"]))

            # Edit starter guide in place preserving full length -> PASS!
            edited_docx = root / "edited.docx"
            make_docx(edited_docx, full_text + " Project-specific updated fault duty 65 kAIC.")
            with zipfile.ZipFile(sub_zip, "w") as zf:
                zf.write(edited_docx, "specs/26 05 73 POWER SYSTEM STUDIES.docx")
            p2 = subprocess.run(
                [sys.executable, "-c", PROBE_CONTAINER_SCRIPT, payload],
                capture_output=True, text=True, check=True,
            )
            r2 = json.loads(p2.stdout.strip().splitlines()[-1])
            self.assertTrue(r2["passed"], msg=f"Unexpected defects: {r2['blocking_defects']}")


class TestArchAv43Hardening(unittest.TestCase):
    def test_native_xhigh_preserved_on_gemini4_neon(self) -> None:
        ctrl = PhasedEffortController(
            {"reasoning_effort": "xhigh"},
            enabled=True,
            model_name="google-cloud/gemini-4-neon",
        )
        self.assertEqual(ctrl.effort_for_next_call(), {"reasoning_effort": "medium"})
        ctrl.record_turn(["write_file"])
        # Omitting reasoning_effort on Vertex Stage 2 preserves native xhigh without explicit-xhigh 400
        self.assertEqual(ctrl.effort_for_next_call(), {})
        self.assertEqual(ctrl.effort_for_next_call(is_summary=True), {"reasoning_effort": "low"})

        changed, nxt = downgrade_effort_on_error(
            {"reasoning_effort": "xhigh"},
            "Thinking level XHIGH is not supported",
            model_name="google-cloud/gemini-4-neon",
        )
        self.assertTrue(changed)
        self.assertEqual(nxt, {})

    def test_bounded_read_image_loader_and_rejection(self) -> None:
        import struct, zlib
        from harness.vision import load_bounded_image

        def make_1x1_png(p: Path) -> None:
            def chunk(tag: bytes, data: bytes) -> bytes:
                return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
            idat = zlib.compress(b"\x00\xff\x00\x00")
            p.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b""))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            img = root / "plan.png"
            make_1x1_png(img)

            class LocalSession:
                workdir = str(root)
                async def write_file(self, path: str, content: str, append: bool = False) -> int:
                    Path(path).write_text(content, encoding="utf-8")
                    return len(content)
                async def exec(self, command: str, timeout_sec: int = 30) -> dict:
                    r = subprocess.run(["/bin/bash", "-c", command], cwd=self.workdir, capture_output=True, text=True, timeout=timeout_sec)
                    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

            sess = LocalSession()
            msg, url = asyncio.run(load_bounded_image(sess, str(img)))
            self.assertIsNotNone(url)
            self.assertTrue(url.startswith("data:image/"))
            self.assertIn("Loaded image", msg)

            err_msg, bad_url = asyncio.run(load_bounded_image(sess, str(root / "doc.pdf")))
            self.assertIsNone(bad_url)
            self.assertIn("not a supported image", err_msg)

    def test_probe_retries_once_on_transient_exec_failure(self) -> None:
        attempts = {"n": 0}

        class FlakySession:
            workdir = "/tmp"
            async def write_file(self, path: str, content: str, append: bool = False) -> int:
                return len(content)
            async def exec(self, command: str, timeout_sec: int = 90) -> dict:
                attempts["n"] += 1
                if attempts["n"] == 1:
                    return {"exit_code": 1, "output": "transient container hiccup"}
                return {"exit_code": 0, "output": json.dumps({"passed": True, "blocking_defects": [], "warnings": [], "checked_paths": [], "modified_files": []})}
            async def log(self, msg: str) -> None:
                pass

        rep = asyncio.run(run_deterministic_probe(FlakySession(), "Check task", "Done."))
        self.assertEqual(attempts["n"], 2)
        self.assertTrue(rep.passed)

    def test_auditor_discards_length_cut_turn_before_verdict(self) -> None:
        from harness.auditor import run_conditional_eor_audit

        class FakeReply:
            def __init__(self, text: str, finish: str, calls: dict | None = None):
                self.text = text
                self.finish = finish
                self.calls = calls or {}
            def message(self) -> dict:
                return {"role": "assistant", "content": self.text}

        class FakeAgent:
            tools = []
            finish_margin = 30
            def __init__(self) -> None:
                self.step = 0
                self.logged: list[str] = []
                self.session = type("S", (), {"workdir": "/app", "log": self._log})()
            async def _log(self, msg: str) -> None:
                self.logged.append(msg)
            async def report(self, reply) -> None:
                pass
            async def stream(self, messages, tool_choice="auto", reserve=30):
                self.step += 1
                if self.step == 1:
                    return FakeReply("AUDIT_PASS (truncated mid-thought", "length", calls={0: {"id": "c1", "name": "bash", "arguments": "{bad"}})
                return FakeReply("AUDIT_PASS", "stop")

        verdict = asyncio.run(run_conditional_eor_audit(FakeAgent(), "Task", [], [{"path": "/app/a.py", "size": 1000}], "Summary"))
        self.assertTrue(verdict.passed)
        self.assertEqual(verdict.skipped_reason, "")

    def test_submission_yaml_v43_gemini4_neon_and_caps(self) -> None:
        yaml_text = (ROOT / "submission.yaml").read_text(encoding="utf-8")
        self.assertIn("model_api: google-cloud/gemini-4-neon", yaml_text)
        self.assertIn('MAX_OUTPUT_TOKENS: "65536"', yaml_text)
        self.assertIn('PLE_MAX_TOTAL_TOKENS: "94000000"', yaml_text)
        self.assertIn('PLE_MAX_VISION_IMAGES: "4"', yaml_text)


if __name__ == "__main__":
    unittest.main()
