"""Stage 2 (M2): Zero-token deterministic hard-gate deliverable probe (`G = 1` guard).

Executes a single pure-stdlib Python probe inside the task container right when
the agent attempts to finish (0 LLM tokens when all gates pass!). Checks:
- Deliverable presence, size (`0 < size < 95 MiB`), and non-placeholder freshness
  against `/tmp/.ple_baseline_snapshot.json`.
- ZIP archive integrity & recursive member checks (`.py`, `.json`, `.csv`, `.xlsx`).
- Python AST syntax check (`ast.parse`) & banned internal temp imports.
- Excel `.xlsx` XML audit: error tokens (`#REF!`, `#DIV/0!`, etc.), uncached
  formulas (`<f>` without `<v>`), and modern functions missing `_xlfn.` prefix.
- IFC4 (`ISO-10303-21` + `IFCPROJECT` + optional `ifcopenshell`) & DXF (`$INSUNITS`
  + optional `ezdxf`).
- JSON/CSV syntax & `NaN`/`Infinity` checks + unresolved `TODO`/`TBD` placeholders.
"""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, field
from typing import Any

from harness.recon import BASELINE_SNAPSHOT_PATH, extract_deliverable_hints

MAX_DELIVERABLE_BYTES = 95 * 1024 * 1024

PROBE_CONTAINER_SCRIPT = r"""
import ast, csv, io, json, os, re, sys, zipfile
import xml.etree.ElementTree as ET

payload = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.isfile(sys.argv[1]) else json.loads(sys.argv[1])
workdir = payload.get("workdir", "/app")
snapshot_path = payload.get("snapshot_path", "/tmp/.ple_baseline_snapshot.json")
expected_paths = payload.get("expected_paths", [])
final_message = payload.get("final_message", "")

baseline = {}
if os.path.isfile(snapshot_path):
    try:
        baseline = json.load(open(snapshot_path, encoding="utf-8")).get("files", {})
    except Exception:
        baseline = {}

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", ".pytest_cache"}
roots = []
for r in (workdir, "/filesystem"):
    if r and os.path.isdir(r) and os.path.realpath(r) not in {os.path.realpath(x) for x in roots}:
        roots.append(r)

modified_files = []
for root in roots:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            if os.path.islink(full):
                continue
            try:
                st = os.stat(full)
            except OSError:
                continue
            prev = baseline.get(full)
            if prev is None or prev.get("size") != st.st_size or prev.get("mtime_ns") != st.st_mtime_ns:
                modified_files.append({"path": full, "size": st.st_size, "mtime_ns": st.st_mtime_ns})

blocking = []
warnings = []
checked = []

EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
MODERN_XL_FUNCS = re.compile(r"\b(XLOOKUP|XMATCH|FILTER|UNIQUE|SORTBY|LET|LAMBDA|TEXTSPLIT|VSTACK|HSTACK)\s*\(", re.I)
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|INSERT_HERE|PLACEHOLDER)\b|\[INSERT[^\]]*\]", re.I)
NAN_TOKEN_RE = re.compile(r"(?:^|[,\s:\[])(?:NaN|Infinity|-Infinity)(?:$|[,\s\]}])")

def resolve_expected(p: str) -> str:
    return p if p.startswith("/") else os.path.join(workdir, p)

def check_xlsx_bytes(label: str, raw: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = zf.namelist()
            sheets = [n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")]
            if not sheets:
                blocking.append(f"XLSX_EMPTY: {label} contains no worksheet XML")
                return
            err_cells = 0
            uncached_formulas = 0
            missing_xlfn = 0
            for sname in sheets:
                try:
                    root = ET.fromstring(zf.read(sname))
                except ET.ParseError as exc:
                    blocking.append(f"XLSX_XML_CORRUPT: {label}:{sname} ({exc})")
                    continue
                for elem in root.iter():
                    tag = elem.tag.rsplit("}", 1)[-1]
                    if tag == "c":
                        f_el = None
                        v_el = None
                        c_type = elem.attrib.get("t", "")
                        for child in elem:
                            ctag = child.tag.rsplit("}", 1)[-1]
                            if ctag == "f":
                                f_el = child
                            elif ctag == "v":
                                v_el = child
                        if c_type == "e" or (v_el is not None and (v_el.text or "").strip() in EXCEL_ERRORS):
                            err_cells += 1
                        if f_el is not None:
                            ftxt = (f_el.text or "").strip()
                            if ftxt and (v_el is None or not (v_el.text or "").strip()):
                                uncached_formulas += 1
                            if ftxt and MODERN_XL_FUNCS.search(ftxt) and "_xlfn." not in ftxt:
                                missing_xlfn += 1
            if err_cells:
                blocking.append(f"XLSX_FORMULA_ERROR: {label} has {err_cells} error cell(s) (#REF!/#DIV/0!/etc.)")
            if uncached_formulas:
                blocking.append(
                    f"XLSX_UNCACHED_FORMULAS: {label} has {uncached_formulas} formula cell(s) without cached <v> values "
                    "(recalculate via LibreOffice in /tmp or write cached values)"
                )
            if missing_xlfn:
                warnings.append(f"XLSX_MODERN_FUNC: {label} has {missing_xlfn} modern formula(s) possibly missing _xlfn. prefix")
            # Generic sparse compliance/constraint register guard (prevents 4-row forfeit on multi-doc corpora)
            if re.search(r"register|compliance|constraint", label, re.I) and len(baseline) >= 15:
                max_rows = 0
                for sname in sheets:
                    try:
                        root = ET.fromstring(zf.read(sname))
                        r_count = sum(1 for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "row")
                        if r_count > max_rows:
                            max_rows = r_count
                    except Exception:
                        pass
                if max_rows < 12:
                    blocking.append(
                        f"REGISTER_SPARSE_COVERAGE: {label} has only {max_rows} row(s) across a {len(baseline)}-file corpus — "
                        "audit ALL project documents/addenda and populate every governing constraint & clause before finishing"
                    )
    except zipfile.BadZipFile:
        blocking.append(f"XLSX_CORRUPT: {label} is not a valid XLSX/ZIP archive")

def check_py_bytes(label: str, raw: bytes):
    try:
        text = raw.decode("utf-8")
        ast.parse(text, filename=label)
        if "/tmp/.ple_" in text or "_ple_runtime" in text:
            blocking.append(f"PY_BANNED_TMP_IMPORT: {label} references temporary harness files")
    except (UnicodeDecodeError, SyntaxError) as exc:
        blocking.append(f"PY_SYNTAX_ERROR: {label}: {exc}")

def check_json_bytes(label: str, raw: bytes):
    try:
        text = raw.decode("utf-8")
        json.loads(text)
        if NAN_TOKEN_RE.search(text):
            blocking.append(f"JSON_NAN_INF: {label} contains NaN/Infinity")
    except Exception as exc:
        blocking.append(f"JSON_INVALID: {label}: {exc}")

def check_csv_bytes(label: str, raw: bytes):
    try:
        text = raw.decode("utf-8", "replace")
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            blocking.append(f"CSV_EMPTY: {label} has 0 rows")
        for idx, row in enumerate(rows[:500], 1):
            for cell in row:
                if cell.strip() in {"NaN", "nan", "Infinity", "-Infinity", "inf", "-inf"}:
                    blocking.append(f"CSV_NAN_INF: {label} row {idx} contains {cell.strip()!r}")
                    return
    except Exception as exc:
        blocking.append(f"CSV_INVALID: {label}: {exc}")

def check_ifc_bytes(label: str, raw: bytes, disk_path: str | None = None):
    head = raw[:4096].decode("utf-8", "replace")
    tail = raw[-1024:].decode("utf-8", "replace")
    if "ISO-10303-21;" not in head or "END-ISO-10303-21;" not in tail:
        blocking.append(f"IFC_INVALID_HEADER: {label} missing ISO-10303-21 start/end markers")
        return
    if b"IFCPROJECT" not in raw.upper():
        blocking.append(f"IFC_MISSING_PROJECT: {label} missing IFCPROJECT entity")
        return
    if disk_path:
        try:
            import ifcopenshell
            model = ifcopenshell.open(disk_path)
            if len(model.by_type("IfcProject")) == 0:
                blocking.append(f"IFC_OPEN_EMPTY: {label} parsed with 0 IfcProject entities")
            else:
                try:
                    import ifcopenshell.validate as ifc_val
                    logger = ifc_val.json_logger()
                    ifc_val.validate(model, logger, express_rules=True)
                    if getattr(logger, "statements", None):
                        blocking.append(
                            f"IFC_SCHEMA_INVALID: {label} has {len(logger.statements)} IFC4 express/schema error(s): "
                            f"{str(logger.statements[0])[:180]}"
                        )
                except Exception:
                    pass
        except ImportError:
            pass
        except Exception as exc:
            blocking.append(f"IFC_PARSE_ERROR: {label}: {exc}")

def check_dxf_bytes(label: str, raw: bytes, disk_path: str | None = None):
    text_tail = raw[-512:].decode("utf-8", "replace")
    if "EOF" not in text_tail:
        blocking.append(f"DXF_TRUNCATED: {label} missing EOF marker")
    if b"$INSUNITS" not in raw:
        warnings.append(f"DXF_UNITS_UNSET: {label} has no explicit $INSUNITS header")
    if disk_path:
        try:
            import ezdxf
            doc = ezdxf.readfile(disk_path)
            auditor = doc.audit()
            if auditor.errors:
                blocking.append(f"DXF_AUDIT_ERRORS: {label} has {len(auditor.errors)} ezdxf audit error(s)")
        except ImportError:
            pass
        except Exception as exc:
            blocking.append(f"DXF_PARSE_ERROR: {label}: {exc}")

def check_text_placeholders(label: str, raw: bytes):
    text = raw[:200_000].decode("utf-8", "replace")
    m = PLACEHOLDER_RE.search(text)
    if m:
        warnings.append(f"PLACEHOLDER_TEXT: {label} contains {m.group(0)!r}")

def inspect_blob(label: str, raw: bytes, ext: str, disk_path: str | None = None, depth: int = 0):
    if len(raw) == 0:
        blocking.append(f"EMPTY_FILE: {label} is 0 bytes")
        return
    if len(raw) > 95 * 1024 * 1024:
        blocking.append(f"OVERSIZED_FILE: {label} exceeds 95 MiB limit ({len(raw)} bytes)")
        return
    if ext == ".py":
        check_py_bytes(label, raw)
    elif ext == ".json":
        check_json_bytes(label, raw)
    elif ext == ".csv":
        check_csv_bytes(label, raw)
    elif ext == ".xlsx":
        check_xlsx_bytes(label, raw)
    elif ext == ".ifc":
        check_ifc_bytes(label, raw, disk_path=disk_path)
    elif ext == ".dxf":
        check_dxf_bytes(label, raw, disk_path=disk_path)
    elif ext in {".md", ".txt", ".yaml", ".yml"}:
        check_text_placeholders(label, raw)
    elif ext == ".pdf":
        if not raw.startswith(b"%PDF-"):
            blocking.append(f"PDF_INVALID_HEADER: {label} does not start with %PDF-")
    elif ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                if "word/document.xml" not in zf.namelist():
                    blocking.append(f"DOCX_INVALID: {label} missing word/document.xml")
        except zipfile.BadZipFile:
            blocking.append(f"DOCX_CORRUPT: {label} is not a valid DOCX/ZIP archive")
    elif ext == ".zip" and depth == 0:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                bad = zf.testzip()
                if bad is not None:
                    blocking.append(f"ZIP_CORRUPT_MEMBER: {label}:{bad}")
                    return
                infos = [i for i in zf.infolist() if not i.is_dir()]
                if not infos:
                    blocking.append(f"ZIP_EMPTY: {label} has 0 files")
                    return
                for info in infos[:100]:
                    inner_ext = os.path.splitext(info.filename)[1].lower()
                    if info.file_size == 0:
                        blocking.append(f"ZIP_ZERO_BYTE_MEMBER: {label}:{info.filename}")
                        continue
                    if info.file_size <= 15 * 1024 * 1024:
                        inspect_blob(f"{label}:{info.filename}", zf.read(info.filename), inner_ext, depth=1)
        except zipfile.BadZipFile:
            blocking.append(f"ZIP_CORRUPT: {label} is not a valid ZIP archive")

# 1. Check every explicit expected deliverable path from the task instruction
mod_set = {m["path"] for m in modified_files}
for raw_p in expected_paths:
    full = resolve_expected(raw_p)
    checked.append(full)
    if not os.path.isfile(full):
        blocking.append(f"MISSING_DELIVERABLE: expected file `{full}` does not exist")
        continue
    if full in baseline and full not in mod_set:
        blocking.append(
            f"UNMODIFIED_PLACEHOLDER: `{full}` existed before the run and was never updated"
        )
        continue
    ext = os.path.splitext(full)[1].lower()
    try:
        blob = open(full, "rb").read()
    except OSError as exc:
        blocking.append(f"UNREADABLE_DELIVERABLE: `{full}` ({exc})")
        continue
    inspect_blob(full, blob, ext, disk_path=full)

# 2. Check all other newly created/modified deliverable-like files
checked_set = set(checked)
for m in modified_files[:80]:
    full = m["path"]
    if full in checked_set:
        continue
    ext = os.path.splitext(full)[1].lower()
    if ext in {".zip", ".xlsx", ".docx", ".pdf", ".ifc", ".dxf", ".py", ".json", ".csv"}:
        if m["size"] <= 25 * 1024 * 1024:
            checked.append(full)
            try:
                blob = open(full, "rb").read()
                inspect_blob(full, blob, ext, disk_path=full)
            except OSError:
                pass

# 3. Check final_message quality (critical for 14/29 rubric tasks)
if not (final_message or "").strip():
    blocking.append("EMPTY_FINAL_MESSAGE: closing summary is empty")
elif PLACEHOLDER_RE.search(final_message):
    warnings.append("FINAL_MESSAGE_PLACEHOLDER: closing summary contains TODO/TBD/placeholder wording")

print(json.dumps({
    "passed": len(blocking) == 0,
    "blocking_defects": blocking,
    "warnings": warnings,
    "checked_paths": checked,
    "modified_files": modified_files[:100],
}))
"""


@dataclass
class ProbeReport:
  passed: bool
  blocking_defects: list[str] = field(default_factory=list)
  warnings: list[str] = field(default_factory=list)
  checked_paths: list[str] = field(default_factory=list)
  modified_files: list[dict[str, Any]] = field(default_factory=list)

  def signature(self) -> str:
    """Normalized signature used by ThrashBreaker to detect identical red loops."""
    return "\n".join(sorted(self.blocking_defects))

  def format_repair_ticket(self, round_num: int, max_rounds: int) -> str:
    """Formats blocking defects into a concise, actionable repair prompt."""
    lines = [
        f"[Deterministic Pre-Finish Gate FAILED — repair round {round_num}/{max_rounds}]",
        "Fix EVERY blocking defect below before finishing (breaking a single hard gate caps PLE score at 0.40 or 0.0):",
    ]
    for i, defect in enumerate(self.blocking_defects, 1):
      lines.append(f"{i}. {defect}")
    if self.warnings:
      lines.append("Warnings to review while fixing:")
      for w in self.warnings[:5]:
        lines.append(f"- {w}")
    lines.append(
        "Re-check the modified deliverable(s) on disk after fixing, then reply with your final summary."
    )
    return "\n".join(lines)


async def run_deterministic_probe(
    session: Any,
    instruction: str,
    final_message: str,
) -> ProbeReport:
  """Executes the zero-token deterministic deliverable probe inside the task container."""
  expected_paths = extract_deliverable_hints(instruction)
  payload = {
      "workdir": session.workdir,
      "snapshot_path": BASELINE_SNAPSHOT_PATH,
      "expected_paths": expected_paths,
      "final_message": final_message,
  }
  script_path = "/tmp/.ple_probe.py"
  payload_path = "/tmp/.ple_probe_in.json"
  try:
    await session.write_file(script_path, PROBE_CONTAINER_SCRIPT, append=False)
    await session.write_file(payload_path, json.dumps(payload), append=False)
    cmd = f"python3 {shlex.quote(script_path)} {shlex.quote(payload_path)}"
    res = await session.exec(cmd, timeout_sec=90)
    if res.get("exit_code") != 0:
      await session.log(
          f"probe: exited {res.get('exit_code')}: {(res.get('output') or '')[:200]}"
      )
      return ProbeReport(passed=True, warnings=["probe_exec_failed"])
    raw = (res.get("output") or "").strip()
    data = json.loads(raw.splitlines()[-1]) if raw else {}
    report = ProbeReport(
        passed=bool(data.get("passed", True)),
        blocking_defects=list(data.get("blocking_defects") or []),
        warnings=list(data.get("warnings") or []),
        checked_paths=list(data.get("checked_paths") or []),
        modified_files=list(data.get("modified_files") or []),
    )
    await session.log(
        f"probe: passed={report.passed} blocking={len(report.blocking_defects)} "
        f"warnings={len(report.warnings)} modified={len(report.modified_files)}"
    )
    return report
  except Exception as exc:  # pylint: disable=broad-except
    await session.log(f"probe: skipped due to error: {exc}")
    return ProbeReport(passed=True, warnings=[f"probe_error: {exc}"])
