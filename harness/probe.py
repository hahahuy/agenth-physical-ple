"""Stage 2 (M2 + M1.5 + M2.5): Zero-token deterministic hard-gate deliverable probe (`G = 1` guard).

Executes a single pure-stdlib Python probe inside the task container right when
the agent attempts to finish (0 LLM tokens when all gates pass!). Checks:
- Deliverable presence, size (`0 < size < 95 MiB`), and non-placeholder freshness
  against `/tmp/.ple_baseline_snapshot.json`.
- M1.5 Unread high-authority governing docs (`AHJ_LETTER`, `ADDENDUM`, `RFI`, `FIELD_DIR`)
  and dynamic compliance-register coverage against `/tmp/.ple_corpus_docs.json`.
- ZIP archive integrity & recursive member checks (`.py`, `.json`, `.csv`, `.xlsx`, `.md`, `.docx`).
- Python AST syntax check (`ast.parse`) & banned internal temp imports.
- Excel `.xlsx` XML audit: error tokens (`#REF!`, `#DIV/0!`, etc.), uncached
  formulas (`<f>` without `<v>`), modern functions missing `_xlfn.` prefix.
- JSON syntax, `NaN`/`Infinity`, AND generic graph referential integrity
  (every edge endpoint in `edges` must exist in `nodes`).
- IFC4 (`ISO-10303-21` + `IFCPROJECT` + `ifcopenshell.validate(..., express_rules=True)`)
  & DXF (`$INSUNITS` + `ezdxf.audit()`).
- Deliverable depth guard on specification/memo/report files (blocks thin/stubbed specs).
- M2.5 Executable self-verifier gate: runs `/tmp/ple_verify_all.py` deterministically
  if present, and prompts once on technical CAD/BIM/code deliverables lacking on-disk
  hard-gate self-verification.
"""

from __future__ import annotations

import json
import shlex
from dataclasses import dataclass, field
from typing import Any

from harness.recon import (
    BASELINE_SNAPSHOT_PATH,
    CORPUS_DOCS_PATH,
    CORPUS_INDEX_PATH,
    extract_deliverable_hints,
)

MAX_DELIVERABLE_BYTES = 95 * 1024 * 1024
SELF_VERIFIER_PATH = "/tmp/ple_verify_all.py"

PROBE_CONTAINER_SCRIPT = r"""
import ast, csv, io, json, os, re, subprocess, sys, zipfile
import xml.etree.ElementTree as ET

payload = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.isfile(sys.argv[1]) else json.loads(sys.argv[1])
workdir = payload.get("workdir", "/app")
snapshot_path = payload.get("snapshot_path", "/tmp/.ple_baseline_snapshot.json")
corpus_docs_path = payload.get("corpus_docs_path", "/tmp/.ple_corpus_docs.json")
corpus_index_path = payload.get("corpus_index_path", "/tmp/.ple_corpus_index.md")
self_verifier_path = payload.get("self_verifier_path", "/tmp/ple_verify_all.py")
expected_paths = payload.get("expected_paths", [])
final_message = payload.get("final_message", "")
accessed_paths = set(payload.get("accessed_paths") or [])
accessed_basenames = {os.path.basename(p).lower() for p in accessed_paths if p}
accessed_bash_blob = (payload.get("accessed_bash_blob") or "").lower()
repair_round = int(payload.get("repair_round", 0))

baseline = {}
if os.path.isfile(snapshot_path):
    try:
        baseline = json.load(open(snapshot_path, encoding="utf-8")).get("files", {})
    except Exception:
        baseline = {}

corpus_meta = {}
if os.path.isfile(corpus_docs_path):
    try:
        corpus_meta = json.load(open(corpus_docs_path, encoding="utf-8"))
    except Exception:
        corpus_meta = {}

corpus_doc_count = len(corpus_meta.get("project_docs") or []) or len(baseline)
high_auth_docs = list(corpus_meta.get("high_auth_docs") or [])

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
REGISTER_NAME_RE = re.compile(r"register|compliance|constraint|requirement.?matrix", re.I)
SPEC_DEPTH_RE = re.compile(r"(?:spec(?:ification)?s?|division[-_\s]?\d+|section[-_\s]?\d{2})", re.I)
MEMO_DEPTH_RE = re.compile(r"(?:memo|report|study|validation|review|basis|disposition|response)", re.I)
CSI_CODE_RE = re.compile(r"\b(\d{2})[\s_-](\d{2})[\s_-](\d{2})\b")

def _docx_word_count(raw: bytes) -> int:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if "word/document.xml" not in zf.namelist():
                return 0
            root = ET.fromstring(zf.read("word/document.xml"))
            text = " ".join((t.text or "") for t in root.iter() if t.tag.rsplit("}", 1)[-1] == "t")
            return len(re.findall(r"[A-Za-z0-9_]+", text))
    except Exception:
        return 0

def _build_template_word_index():
    # Indexes starter guide/template text & docx files by CSI code and normalized stem.
    idx_csi = {}
    idx_stem = {}
    for path, meta in baseline.items():
        if re.search(r"(?:^|/)(?:output|submission|artifacts)/", path, re.I):
            continue
        ext = (meta.get("ext") or os.path.splitext(path)[1]).lower()
        sz = int(meta.get("size") or 0)
        if ext not in {".docx", ".md", ".txt"} or sz < 4000 or sz > 12 * 1024 * 1024:
            continue
        if not os.path.isfile(path):
            continue
        try:
            raw = open(path, "rb").read()
            wc = _docx_word_count(raw) if ext == ".docx" else len(re.findall(r"[A-Za-z0-9_]+", raw.decode("utf-8", "replace")))
        except Exception:
            continue
        if wc < 400:
            continue
        bn = os.path.basename(path)
        m = CSI_CODE_RE.search(bn)
        if m:
            code = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            if wc > idx_csi.get(code, (0, ""))[0]:
                idx_csi[code] = (wc, path)
        stem = re.sub(r"[^a-z0-9]+", "", os.path.splitext(bn)[0].lower())
        if len(stem) >= 6 and wc > idx_stem.get(stem, (0, ""))[0]:
            idx_stem[stem] = (wc, path)
    return idx_csi, idx_stem

TEMPLATE_CSI_WC, TEMPLATE_STEM_WC = _build_template_word_index()

def check_template_fidelity(label: str, word_count: int):
    bn = os.path.basename(label.split(":")[-1])
    matched = None
    m = CSI_CODE_RE.search(bn)
    if m:
        code = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        if code in TEMPLATE_CSI_WC:
            matched = TEMPLATE_CSI_WC[code]
    if matched is None:
        stem = re.sub(r"[^a-z0-9]+", "", os.path.splitext(bn)[0].lower())
        if stem in TEMPLATE_STEM_WC:
            matched = TEMPLATE_STEM_WC[stem]
    if matched is not None:
        src_wc, src_path = matched
        if src_wc >= 500 and word_count < int(src_wc * 0.35):
            ratio = word_count / max(src_wc, 1)
            blocking.append(
                f"TEMPLATE_FIDELITY_STUB: {label} has only {word_count} words vs starter guide/template "
                f"`{src_path}` ({src_wc} words, ratio={ratio:.2f} < 0.35). Copy the starter guide template "
                "and edit it IN PLACE preserving full boilerplate/sections — NEVER rewrite a short summary from scratch!"
            )

def resolve_expected(p: str) -> str:
    return p if p.startswith("/") else os.path.join(workdir, p)

def min_register_rows() -> int:
    if corpus_doc_count >= 12:
        return min(28, max(15, int(corpus_doc_count * 0.6)))
    return 12

def check_register_count(label: str, row_count: int):
    if not REGISTER_NAME_RE.search(label):
        return
    if len(baseline) < 15 and corpus_doc_count < 12:
        return
    req_min = min_register_rows()
    if row_count < req_min:
        blocking.append(
            f"REGISTER_LOW_COVERAGE: {label} has only {row_count} row(s) across a {corpus_doc_count}-doc corpus "
            f"(expected >= {req_min}). Sweep {corpus_index_path} and ALL project docs/addenda/RFIs to capture "
            "every governing hard requirement & code clause before finishing."
        )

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
            max_rows = 0
            for sname in sheets:
                try:
                    root = ET.fromstring(zf.read(sname))
                except ET.ParseError as exc:
                    blocking.append(f"XLSX_XML_CORRUPT: {label}:{sname} ({exc})")
                    continue
                r_count = 0
                for elem in root.iter():
                    tag = elem.tag.rsplit("}", 1)[-1]
                    if tag == "row":
                        r_count += 1
                    elif tag == "c":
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
                if r_count > max_rows:
                    max_rows = r_count
            if err_cells:
                blocking.append(f"XLSX_FORMULA_ERROR: {label} has {err_cells} error cell(s) (#REF!/#DIV/0!/etc.)")
            if uncached_formulas:
                blocking.append(
                    f"XLSX_UNCACHED_FORMULAS: {label} has {uncached_formulas} formula cell(s) without cached <v> values "
                    "(recalculate via LibreOffice in /tmp or write cached values)"
                )
            if missing_xlfn:
                warnings.append(f"XLSX_MODERN_FUNC: {label} has {missing_xlfn} modern formula(s) possibly missing _xlfn. prefix")
            check_register_count(label, max(0, max_rows - 1))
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

def _check_graph_refs(label: str, obj, depth: int = 0):
    if depth > 4:
        return
    if isinstance(obj, dict):
        if "nodes" in obj and "edges" in obj and isinstance(obj["edges"], list):
            nodes_raw = obj["nodes"]
            node_ids = set()
            if isinstance(nodes_raw, dict):
                node_ids = {str(k) for k in nodes_raw.keys()}
            elif isinstance(nodes_raw, list):
                for item in nodes_raw:
                    if isinstance(item, str):
                        node_ids.add(item)
                    elif isinstance(item, dict):
                        for k in ("id", "name", "node_id", "key", "code"):
                            if k in item and item[k] is not None:
                                node_ids.add(str(item[k]))
                                break
            if node_ids:
                missing_eps = []
                for edge in obj["edges"][:500]:
                    eps = []
                    if isinstance(edge, dict):
                        for pair in (("from", "to"), ("source", "target"), ("src", "dst"), ("u", "v"), ("start", "end"), ("a", "b")):
                            if pair[0] in edge and pair[1] in edge:
                                eps.extend([edge[pair[0]], edge[pair[1]]])
                        for lk in ("endpoints", "nodes"):
                            if isinstance(edge.get(lk), list):
                                eps.extend(edge[lk])
                    elif isinstance(edge, (list, tuple)) and len(edge) >= 2:
                        eps.extend([edge[0], edge[1]])
                    for ep in eps:
                        if isinstance(ep, str) and ep and ep not in node_ids:
                            missing_eps.append(ep)
                if missing_eps:
                    uniq = sorted(set(missing_eps))[:8]
                    blocking.append(
                        f"JSON_GRAPH_DANGLING_EDGE: {label} references edge endpoint(s) {uniq} not present in `nodes`"
                    )
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _check_graph_refs(label, v, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:50]:
            if isinstance(v, dict):
                _check_graph_refs(label, v, depth + 1)

def check_json_bytes(label: str, raw: bytes):
    try:
        text = raw.decode("utf-8")
        parsed = json.loads(text)
        if NAN_TOKEN_RE.search(text):
            blocking.append(f"JSON_NAN_INF: {label} contains NaN/Infinity")
        _check_graph_refs(label, parsed)
        if REGISTER_NAME_RE.search(label):
            if isinstance(parsed, list):
                check_register_count(label, len(parsed))
            elif isinstance(parsed, dict):
                best = max((len(v) for v in parsed.values() if isinstance(v, list)), default=len(parsed))
                check_register_count(label, best)
    except Exception as exc:
        blocking.append(f"JSON_INVALID: {label}: {exc}")

def check_csv_bytes(label: str, raw: bytes):
    try:
        text = raw.decode("utf-8", "replace")
        rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
        if not rows:
            blocking.append(f"CSV_EMPTY: {label} has 0 rows")
            return
        for idx, row in enumerate(rows[:500], 1):
            for cell in row:
                if cell.strip() in {"NaN", "nan", "Infinity", "-Infinity", "inf", "-inf"}:
                    blocking.append(f"CSV_NAN_INF: {label} row {idx} contains {cell.strip()!r}")
                    return
        check_register_count(label, max(0, len(rows) - 1))
    except Exception as exc:
        blocking.append(f"CSV_INVALID: {label}: {exc}")

def _check_ifc_2d_overlaps(label: str, model):
    # Pure ifcopenshell 2D AABB building overlap & aspect-ratio check (0 LLM tokens, bounded <2s).
    try:
        import ifcopenshell.util.placement as ifc_place
        import time as _t
        t0 = _t.monotonic()
        boxes = []
        elems = list(model.by_type("IfcBuilding"))
        if not elems or all(getattr(e, "Representation", None) is None for e in elems):
            # Fallback: look at named building-like proxies if buildings hold geometry via proxies
            elems = [e for e in model.by_type("IfcBuildingElementProxy") if getattr(e, "Representation", None) is not None]
        for ent in elems[:40]:
            if _t.monotonic() - t0 > 2.0:
                break
            rep = getattr(ent, "Representation", None)
            plc = getattr(ent, "ObjectPlacement", None)
            if rep is None or plc is None:
                continue
            try:
                mat = ifc_place.get_local_placement(plc)
                tx, ty = float(mat[0][3]), float(mat[1][3])
                # Extract 2D footprint dimensions from IfcRectangleProfileDef or polyline points
                xs, ys = [], []
                for r in getattr(rep, "Representations", None) or []:
                    for item in getattr(r, "Items", None) or []:
                        prof = getattr(item, "SweptArea", None)
                        if prof is None:
                            continue
                        if prof.is_a("IfcRectangleProfileDef"):
                            hx = float(prof.XDim) / 2.0
                            hy = float(prof.YDim) / 2.0
                            # Account for profile local offset if present
                            px = py = 0.0
                            pos = getattr(prof, "Position", None)
                            if pos and getattr(pos, "Location", None):
                                coords = pos.Location.Coordinates
                                px, py = float(coords[0]), float(coords[1])
                            # Rotate corners by placement 2x2 rotation
                            r00, r01 = float(mat[0][0]), float(mat[0][1])
                            r10, r11 = float(mat[1][0]), float(mat[1][1])
                            for dx in (-hx, hx):
                                for dy in (-hy, hy):
                                    lx, ly = px + dx, py + dy
                                    xs.append(tx + r00 * lx + r01 * ly)
                                    ys.append(ty + r10 * lx + r11 * ly)
                        elif prof.is_a("IfcArbitraryClosedProfileDef"):
                            curve = getattr(prof, "OuterCurve", None)
                            pts = getattr(curve, "Points", None) or []
                            r00, r01 = float(mat[0][0]), float(mat[0][1])
                            r10, r11 = float(mat[1][0]), float(mat[1][1])
                            for pt in pts:
                                c = getattr(pt, "Coordinates", None)
                                if c and len(c) >= 2:
                                    lx, ly = float(c[0]), float(c[1])
                                    xs.append(tx + r00 * lx + r01 * ly)
                                    ys.append(ty + r10 * lx + r11 * ly)
                if xs and ys:
                    name = (getattr(ent, "Name", None) or f"#{ent.id()}").strip()
                    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
                    w, h = maxx - minx, maxy - miny
                    if w > 0.1 and h > 0.1:
                        boxes.append((name, minx, miny, maxx, maxy))
                        asp = max(w, h) / min(w, h)
                        if asp > 5.0:
                            warnings.append(f"IFC_EXTREME_ASPECT: {label} entity `{name}` bbox aspect ratio {asp:.2f} > 5.0 ({w:.1f}x{h:.1f})")
            except Exception:
                continue
        overlaps = []
        for i in range(len(boxes)):
            n1, x1a, y1a, x1b, y1b = boxes[i]
            for j in range(i + 1, len(boxes)):
                n2, x2a, y2a, x2b, y2b = boxes[j]
                if n1 == n2:
                    continue
                ox = min(x1b, x2b) - max(x1a, x2a)
                oy = min(y1b, y2b) - max(y1a, y2a)
                if ox > 0.05 and oy > 0.05:
                    overlaps.append(f"`{n1}` overlaps `{n2}` ({ox:.2f}x{oy:.2f})")
        if overlaps:
            blocking.append(
                f"IFC_BUILDING_OVERLAP: {label} has {len(overlaps)} 2D footprint overlap(s): "
                + "; ".join(overlaps[:6])
            )
    except Exception:
        pass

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
                _check_ifc_2d_overlaps(label, model)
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

def check_text_depth_and_placeholders(label: str, text: str):
    m = PLACEHOLDER_RE.search(text[:200_000])
    if m:
        warnings.append(f"PLACEHOLDER_TEXT: {label} contains {m.group(0)!r}")
    if REGISTER_NAME_RE.search(label):
        # Count markdown table data rows (lines starting with | excluding separator)
        trows = [l for l in text.splitlines() if l.strip().startswith("|") and not re.match(r"^\|\s*[-:|\s]+\|$", l.strip())]
        if len(trows) >= 2:
            check_register_count(label, len(trows) - 1)
    if len(baseline) >= 4:
        words = len(re.findall(r"[A-Za-z0-9_]+", text))
        check_template_fidelity(label, words)
        base = os.path.basename(label.split(":")[-1])
        if SPEC_DEPTH_RE.search(base) and words < 180:
            blocking.append(
                f"DELIVERABLE_THIN_SPEC: {label} has only {words} words (<180). "
                "Expand into a complete engineering specification covering all required parts, standards, submittals, and execution clauses."
            )
        elif MEMO_DEPTH_RE.search(base) and words < 100:
            blocking.append(
                f"DELIVERABLE_THIN_MEMO: {label} has only {words} words (<100). "
                "Provide complete engineering rationale, governing references, and quantitative findings."
            )

def check_docx_bytes(label: str, raw: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if "word/document.xml" not in zf.namelist():
                blocking.append(f"DOCX_INVALID: {label} missing word/document.xml")
                return
            root = ET.fromstring(zf.read("word/document.xml"))
            text = " ".join((t.text or "") for t in root.iter() if t.tag.rsplit("}", 1)[-1] == "t")
            check_text_depth_and_placeholders(label, text)
    except zipfile.BadZipFile:
        blocking.append(f"DOCX_CORRUPT: {label} is not a valid DOCX/ZIP archive")
    except ET.ParseError as exc:
        blocking.append(f"DOCX_XML_CORRUPT: {label}: {exc}")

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
        check_text_depth_and_placeholders(label, raw[:250_000].decode("utf-8", "replace"))
    elif ext == ".pdf":
        if not raw.startswith(b"%PDF-"):
            blocking.append(f"PDF_INVALID_HEADER: {label} does not start with %PDF-")
    elif ext == ".docx":
        check_docx_bytes(label, raw)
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
    if ext in {".zip", ".xlsx", ".docx", ".pdf", ".ifc", ".dxf", ".py", ".json", ".csv", ".md", ".txt"}:
        if m["size"] <= 25 * 1024 * 1024:
            checked.append(full)
            try:
                blob = open(full, "rb").read()
                inspect_blob(full, blob, ext, disk_path=full)
            except OSError:
                pass

# 3. M1.5 Unread high-authority governing docs check (single-shot on repair_round == 0)
index_was_consulted = (
    corpus_index_path in accessed_paths
    or os.path.basename(corpus_index_path).lower() in accessed_bash_blob
    or "ple_corpus_index" in accessed_bash_blob
)
if repair_round == 0 and high_auth_docs and not index_was_consulted and len(modified_files) > 0:
    unread_high = []
    for hp in high_auth_docs:
        bn = os.path.basename(hp).lower()
        if hp not in accessed_paths and bn not in accessed_basenames and bn not in accessed_bash_blob:
            unread_high.append(hp)
    if unread_high:
        blocking.append(
            f"UNREAD_GOVERNING_DOCS: {len(unread_high)} high-authority governing file(s) (AHJ/Addendum/RFI) were "
            f"never inspected and {corpus_index_path} was not consulted: {', '.join(unread_high[:8])}. "
            f"Inspect {corpus_index_path} or these governing files and verify every clause is reflected in your deliverables."
        )

# 4. M2.5 Executable self-verifier gate (ONLY on actual CAD/BIM deliverables or explicitly expected .py deliverables)
expected_resolved = {resolve_expected(p) for p in expected_paths}
has_tech_deliverable = any(
    ((os.path.splitext(m["path"])[1].lower() in {".ifc", ".dxf"} and m["size"] >= 400)
     or (os.path.splitext(m["path"])[1].lower() == ".py"
         and m["size"] >= 400
         and (m["path"] in expected_resolved or os.path.basename(m["path"]).lower() == "solution.py")))
    for m in modified_files
)
if os.path.isfile(self_verifier_path):
    try:
        proc = subprocess.run(
            ["python3", self_verifier_path],
            cwd=workdir if os.path.isdir(workdir) else None,
            capture_output=True, text=True, timeout=30
        )
        if proc.returncode != 0:
            err_tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-500:]
            blocking.append(
                f"SELF_VERIFIER_FAILED: `{self_verifier_path}` exited with code {proc.returncode}:\n{err_tail}"
            )
    except subprocess.TimeoutExpired:
        warnings.append(f"SELF_VERIFIER_TIMEOUT: `{self_verifier_path}` exceeded 30s timeout")
    except Exception as exc:
        warnings.append(f"SELF_VERIFIER_ERR: {exc}")
elif repair_round == 0 and has_tech_deliverable:
    blocking.append(
        f"MISSING_SELF_VERIFICATION: technical CAD/BIM/routing/code deliverable detected without `{self_verifier_path}`. "
        f"Write and run `{self_verifier_path}` loading your ACTUAL saved deliverable from disk and asserting EVERY geometric & topological hard gate: "
        "(a) 0 pairwise building/equipment/obstacle/road overlaps & clearances, (b) valid bounding-box aspect ratios & exact units, "
        "(c) 100% network/service connectivity from source/service entry to every served consumer/row, and "
        "(d) schema graph referential integrity (every edge endpoint exists in `nodes`) — exit 0 only when ALL checks pass."
    )

# 5. Check final_message quality (critical for 14/29 rubric tasks)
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
    accessed_paths: list[str] | None = None,
    accessed_bash_blob: str = "",
    repair_round: int = 0,
) -> ProbeReport:
  """Executes the zero-token deterministic deliverable probe inside the task container."""
  expected_paths = extract_deliverable_hints(instruction)
  payload = {
      "workdir": session.workdir,
      "snapshot_path": BASELINE_SNAPSHOT_PATH,
      "corpus_docs_path": CORPUS_DOCS_PATH,
      "corpus_index_path": CORPUS_INDEX_PATH,
      "self_verifier_path": SELF_VERIFIER_PATH,
      "expected_paths": expected_paths,
      "final_message": final_message,
      "accessed_paths": list(accessed_paths or [])[:300],
      "accessed_bash_blob": accessed_bash_blob[-40_000:],
      "repair_round": repair_round,
  }
  script_path = "/tmp/.ple_probe.py"
  payload_path = "/tmp/.ple_probe_in.json"
  try:
    await session.write_file(script_path, PROBE_CONTAINER_SCRIPT, append=False)
    await session.write_file(payload_path, json.dumps(payload), append=False)
    cmd = f"python3 {shlex.quote(script_path)} {shlex.quote(payload_path)}"
    res = await session.exec(cmd, timeout_sec=90)
    if res.get("exit_code") != 0:
      # Retry once on transient container exec failure/timeout before marking unchecked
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
