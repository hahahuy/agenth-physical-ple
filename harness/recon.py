"""Stage 1 (M1 + M1.5): Zero-LLM Phase-0 workspace recon, authority precedence,
baseline snapshot & zero-token Corpus Clause Harvester.

Runs a pure-stdlib Python script once inside the task container before Turn 1
(0 LLM tokens, <4s) to:
1. Snapshot existing file sizes & mtimes to `/tmp/.ple_baseline_snapshot.json`
   (enabling Stage 2 placeholder detection and verified rollback).
2. Inventory workspace files across `workdir` and `/filesystem` with document
   revision/authority priority flags (`AHJ > Addendum > RFI > IFC > Bid`).
3. Harvest mandatory engineering clauses, requirement IDs, and governing limits
   from multi-doc corpora (`file_count >= 6`) into `/tmp/.ple_corpus_index.md`
   and `/tmp/.ple_corpus_docs.json` at zero LLM token cost (eliminating missed
   governing addenda and low `register_recall_hard`).
4. Probe installed Python engineering packages & CLI tools in the container.
"""

from __future__ import annotations

import json
import re
import shlex
from typing import Any

BASELINE_SNAPSHOT_PATH = "/tmp/.ple_baseline_snapshot.json"
CORPUS_INDEX_PATH = "/tmp/.ple_corpus_index.md"
CORPUS_DOCS_PATH = "/tmp/.ple_corpus_docs.json"
MAX_MANIFEST_CHARS = 10_500

# Generic regex extracting explicit output/deliverable paths from task instructions
# (zero task-ID hardcoding).
_DELIVERABLE_PATH_RE = re.compile(
    r"(?:^|[\s`'\"(])((?:/(?:app|filesystem)/[^\s`'\"(),;]+|"
    r"(?:output|submission)/[^\s`'\"(),;]+)\."
    r"(?:zip|py|ifc|dxf|xlsx|xls|docx|pdf|csv|json|md|txt|yaml|yml|pptx))"
    r"(?=$|[\s`'\"(),;:.])",
    re.I,
)

# Pure stdlib container-side Phase-0 recon + optional bounded clause harvester.
RECON_CONTAINER_SCRIPT = r"""
import importlib.util, io, json, os, re, shutil, subprocess, sys, time, zipfile
import xml.etree.ElementTree as ET

workdir = sys.argv[1] if len(sys.argv) > 1 else "/app"
snapshot_path = sys.argv[2] if len(sys.argv) > 2 else "/tmp/.ple_baseline_snapshot.json"
do_harvest = (sys.argv[3] == "1") if len(sys.argv) > 3 else False
corpus_index_path = sys.argv[4] if len(sys.argv) > 4 else "/tmp/.ple_corpus_index.md"
corpus_docs_path = sys.argv[5] if len(sys.argv) > 5 else "/tmp/.ple_corpus_docs.json"

roots = []
for r in (workdir, "/filesystem"):
    if r and os.path.isdir(r) and os.path.realpath(r) not in {os.path.realpath(x) for x in roots}:
        roots.append(r)

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", ".pytest_cache", ".mypy_cache"}
AUTHORITY_RULES = [
    (1, "AHJ_LETTER", re.compile(r"\bahj\b|plan.?check|city.?review|permit.?comment|building.?official", re.I)),
    (2, "ADDENDUM", re.compile(r"\baddend(?:um|a)\b|\bbulletin\b|\basi\b", re.I)),
    (3, "RFI", re.compile(r"\brfi\b|\bclarification\b|\bresponse\b", re.I)),
    (4, "FIELD_DIR", re.compile(r"field.?dir|change.?order|\bfco\b|\bcor\b|\bdirective\b", re.I)),
    (5, "IFC_SPEC", re.compile(r"\bifc\b|issued.?for.?const|\bspec(?:ification)?s?\b|\bdivision\b", re.I)),
    (6, "BID_PERMIT", re.compile(r"\bbid\b|\bpermit\b|\bsubmittal\b", re.I)),
    (7, "SUPERSEDED_OR_ARCHIVE", re.compile(r"\barchive\b|\bsuperseded\b|\bobsolete\b|\bpreliminary\b|\bdraft\b|\bold\b", re.I)),
]

def classify_authority(rel_path: str):
    norm = re.sub(r"[_.\-/]+", " ", rel_path)
    for rank, label, pat in AUTHORITY_RULES:
        if pat.search(norm):
            return rank, label
    return 8, "PROJECT_FILE"

files = []
snapshot = {}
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
            ext = os.path.splitext(fn)[1].lower()
            rank, tag = classify_authority(full)
            snapshot[full] = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "ext": ext,
            }
            files.append({
                "path": full,
                "size": st.st_size,
                "ext": ext,
                "authority_rank": rank,
                "authority_tag": tag,
            })

with open(snapshot_path, "w", encoding="utf-8") as fh:
    json.dump({"roots": roots, "files": snapshot}, fh)

pkgs = [
    "numpy", "scipy", "pandas", "openpyxl", "pypdf", "fitz", "pdfplumber",
    "docx", "pptx", "ezdxf", "ifcopenshell", "pint", "sympy", "PIL", "matplotlib",
]
available_pkgs = [p for p in pkgs if importlib.util.find_spec(p) is not None]
available_bins = [b for b in ("pdftotext", "pdfinfo", "libreoffice", "soffice", "unzip", "jq") if shutil.which(b)]

# --- M1.5 Zero-Token Corpus Clause Harvester (bounded <4.5s, <=250 docs) ---
harvest_stats = {
    "enabled": False,
    "docs_indexed": 0,
    "clauses_found": 0,
    "req_ids_found": 0,
    "high_auth_docs": [],
    "project_docs": [],
    "sample_req_ids": [],
}

TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".eml", ".rst", ".ini", ".cfg"}
RICH_EXTS = {".docx", ".xlsx", ".pdf"}
OUTPUT_PATH_RE = re.compile(r"(?:^|/)(?:output|submission|artifacts)(?:/|$)", re.I)
CLAUSE_RE = re.compile(
    r"\b(?:shall|must|required|prohibit(?:ed)?|minimum|maximum|not\s+exceed|no\s+more\s+than|"
    r"at\s+least|clearance|tolerance|limit|supersede[sd]?|revis(?:ed|ion)|addend(?:um|a)|"
    r"rfi[-\s#]*\d+|ahj|asce|aci|aisc|nec|nfpa|ashrae|ibc|astm|ieee|ul\s*\d+|ansi|"
    r"factor\s+of\s+safety|drift|deflection|ampacity|voltage\s+drop|clash|setback|budget|cap)\b",
    re.I,
)
REQ_ID_RE = re.compile(
    r"\b(?:RFI[-\s#]?\d{1,4}|ADD(?:ENDUM)?[-\s#]?\d{1,3}|ASI[-\s#]?\d{1,3}|"
    r"R-?\d{2,6}(?:-\d{1,3})?|R-[A-Z]{2,8}(?:-[A-Z0-9]{1,8})?|"
    r"Section\s+\d{2}\s+\d{2}\s+\d{2}|Item\s*#?\s*\d{1,4})\b"
)

def extract_text_fast(path: str, ext: str, has_pdftotext: bool) -> str:
    try:
        if ext in TEXT_EXTS:
            with open(path, "rb") as fh:
                return fh.read(120_000).decode("utf-8", "replace")
        if ext == ".docx":
            with zipfile.ZipFile(path) as zf:
                if "word/document.xml" not in zf.namelist():
                    return ""
                root = ET.fromstring(zf.read("word/document.xml"))
                parts = []
                for p in root.iter():
                    if p.tag.rsplit("}", 1)[-1] == "p":
                        txt = "".join(t.text or "" for t in p.iter() if t.tag.rsplit("}", 1)[-1] == "t").strip()
                        if txt:
                            parts.append(txt)
                return "\n".join(parts)[:120_000]
        if ext == ".xlsx":
            with zipfile.ZipFile(path) as zf:
                if "xl/sharedStrings.xml" not in zf.namelist():
                    return ""
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                strs = []
                for si in root.iter():
                    if si.tag.rsplit("}", 1)[-1] == "si":
                        txt = "".join(t.text or "" for t in si.iter() if t.tag.rsplit("}", 1)[-1] == "t").strip()
                        if txt:
                            strs.append(txt)
                return "\n".join(strs)[:100_000]
        if ext == ".pdf" and has_pdftotext:
            proc = subprocess.run(
                ["pdftotext", "-q", "-l", "12", path, "-"],
                capture_output=True, text=True, timeout=1.5
            )
            if proc.returncode == 0:
                return (proc.stdout or "")[:100_000]
    except Exception:
        return ""
    return ""

if do_harvest and len(files) >= 6:
    harvest_stats["enabled"] = True
    t0 = time.monotonic()
    has_pdftotext = "pdftotext" in available_bins
    # Prioritize high-authority files first, skip output/archive folders
    cand_docs = [
        f for f in files
        if (f["ext"] in TEXT_EXTS or f["ext"] in RICH_EXTS)
        and f["size"] <= 12 * 1024 * 1024
        and not OUTPUT_PATH_RE.search(f["path"])
    ]
    cand_docs.sort(key=lambda x: (x["authority_rank"], x["path"]))
    non_archive = [f for f in cand_docs if f["authority_rank"] != 7]
    harvest_stats["project_docs"] = [f["path"] for f in non_archive[:300]]
    harvest_stats["high_auth_docs"] = [
        f["path"] for f in non_archive if f["authority_rank"] <= 4
    ][:60]

    index_lines = [
        "# Zero-Token Phase-0 Corpus Clause & Requirement Index",
        f"Indexed from roots: {', '.join(roots)} | Project docs: {len(non_archive)}",
        "Sorted by governing authority: AHJ_LETTER > ADDENDUM > RFI > FIELD_DIR > IFC_SPEC > BID_PERMIT > PROJECT_FILE",
        "",
    ]
    all_req_ids = set()
    total_clauses = 0
    docs_indexed = 0

    for f in non_archive[:250]:
        if time.monotonic() - t0 > 4.5:
            index_lines.append("... (time budget 4.5s reached; inspect remaining files directly if needed)")
            break
        raw_txt = extract_text_fast(f["path"], f["ext"], has_pdftotext)
        if not raw_txt.strip():
            continue
        docs_indexed += 1
        found_ids = sorted(set(m.group(0).strip() for m in REQ_ID_RE.finditer(raw_txt)))[:30]
        all_req_ids.update(found_ids)
        doc_clauses = []
        seen_c = set()
        for lineno, line in enumerate(raw_txt.splitlines(), 1):
            clean = " ".join(line.split())
            if len(clean) < 18 or len(clean) > 420:
                continue
            if CLAUSE_RE.search(clean) or REQ_ID_RE.search(clean):
                key = clean[:80].lower()
                if key not in seen_c:
                    seen_c.add(key)
                    doc_clauses.append((lineno, clean[:260]))
                    if len(doc_clauses) >= 18:
                        break
        total_clauses += len(doc_clauses)
        index_lines.append(f"## [{f['authority_tag']}] {f['path']} ({f['size']:,} B)")
        if found_ids:
            index_lines.append(f"IDs: {', '.join(found_ids[:20])}")
        if doc_clauses:
            for ln, cl in doc_clauses:
                index_lines.append(f"- L{ln}: {cl}")
        else:
            snippet = " ".join(raw_txt.split())[:200]
            index_lines.append(f"- Preview: {snippet}")
        index_lines.append("")

    with open(corpus_index_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(index_lines))

    harvest_stats["docs_indexed"] = docs_indexed
    harvest_stats["clauses_found"] = total_clauses
    harvest_stats["req_ids_found"] = len(all_req_ids)
    harvest_stats["sample_req_ids"] = sorted(all_req_ids)[:25]

    with open(corpus_docs_path, "w", encoding="utf-8") as fh:
        json.dump(harvest_stats, fh)

out = {
    "roots": roots,
    "file_count": len(files),
    "files": files[:400],
    "truncated": len(files) > 400,
    "available_pkgs": available_pkgs,
    "available_bins": available_bins,
    "harvest": {
        "enabled": harvest_stats["enabled"],
        "docs_indexed": harvest_stats["docs_indexed"],
        "clauses_found": harvest_stats["clauses_found"],
        "req_ids_found": harvest_stats["req_ids_found"],
        "high_auth_count": len(harvest_stats["high_auth_docs"]),
        "project_doc_count": len(harvest_stats["project_docs"]),
        "sample_req_ids": harvest_stats["sample_req_ids"][:15],
    },
}
print(json.dumps(out))
"""


def extract_deliverable_hints(instruction: str) -> list[str]:
  """Extracts explicit deliverable file paths mentioned in the task instruction."""
  seen: set[str] = set()
  hints: list[str] = []
  for match in _DELIVERABLE_PATH_RE.finditer(instruction or ""):
    path = match.group(1).rstrip(".,;:")
    if path not in seen:
      seen.add(path)
      hints.append(path)
  return hints


def format_manifest(
    recon_data: dict[str, Any],
    instruction: str,
    mcp_names: list[str] | None = None,
    max_chars: int = MAX_MANIFEST_CHARS,
) -> str:
  """Formats deterministic Phase-0 recon output into a compact prompt section."""
  files = recon_data.get("files") or []
  lines: list[str] = [
      "## Phase-0 Workspace Inventory (Deterministic, 0-Token Recon)",
      f"- Roots scanned: {', '.join(recon_data.get('roots') or ['/app'])} "
      f"({recon_data.get('file_count', len(files))} files)",
  ]
  pkgs = recon_data.get("available_pkgs") or []
  bins = recon_data.get("available_bins") or []
  if pkgs or bins:
    lines.append(
        f"- Container tools: python=[{', '.join(pkgs)}] | cli=[{', '.join(bins)}]"
    )
  if mcp_names:
    lines.append(
        f"- Local MCP servers active: {', '.join(mcp_names)} "
        "(inspect emails/docs/apps via MCP tools before finalizing!)"
    )

  hints = extract_deliverable_hints(instruction)
  if hints:
    lines.append(
        "- Explicit deliverable paths spotted in prompt: " + ", ".join(hints[:12])
    )

  harvest = recon_data.get("harvest") or {}
  if harvest.get("enabled") and harvest.get("docs_indexed", 0) > 0:
    sample_ids = harvest.get("sample_req_ids") or []
    id_note = f" | sample IDs: {', '.join(sample_ids[:10])}" if sample_ids else ""
    lines.append(
        f"- **Zero-Token Corpus Checklist Index:** `{CORPUS_INDEX_PATH}` "
        f"({harvest['docs_indexed']}/{harvest.get('project_doc_count', harvest['docs_indexed'])} docs indexed, "
        f"{harvest['clauses_found']} clauses, {harvest['req_ids_found']} IDs{id_note}). "
        "Use this ONLY as a completeness checklist to verify ZERO governing docs/IDs were missed — "
        "ALWAYS read full primary docs/addenda/RFIs directly before solving!"
    )

  # Highlight high-authority / revision-governing files first
  high_auth = [f for f in files if f.get("authority_rank", 8) <= 6]
  superseded = [f for f in files if f.get("authority_rank", 8) == 7]
  if high_auth:
    lines.append(
        "- Authority precedence reminder: AHJ_LETTER > ADDENDUM > RFI > "
        "FIELD_DIR > IFC_SPEC > BID_PERMIT (superseding earlier drafts)."
    )
    lines.append("- Priority/Governing files detected:")
    for f in sorted(high_auth, key=lambda x: (x["authority_rank"], x["path"]))[:25]:
      lines.append(
          f"  [{f['authority_tag']}] {f['path']} ({f['size']:,} B)"
      )
  if superseded:
    lines.append(
        f"- Potentially superseded/archive files ({len(superseded)}): "
        + ", ".join(f["path"] for f in superseded[:8])
    )

  # Highlight any workspace-provided validators, schemas, templates, or brief docs
  helpers = [
      f["path"] for f in files
      if re.search(r"(task|brief|schema|template|validat|check|verify|rubric|spec)", f["path"], re.I)
  ]
  if helpers:
    lines.append(
        "- Key briefs / schemas / templates / local checkers (read & run these early!): "
        + ", ".join(helpers[:15])
    )

  lines.append(
      "- **Engineering Execution Rules (High-Yield):** "
      "(1) **Register-Everything Rule:** On compliance/constraint register tasks, EVERY governing requirement "
      "and code limit your design satisfies MUST ALSO be logged as an explicit row in the register (unregistered "
      "satisfied constraints earn ZERO credit) — cross-check your register against ALL project docs and "
      f"`{CORPUS_INDEX_PATH}`. "
      "(2) **Template-Preserving Edit Rule:** Whenever starter guide specifications, templates, or forms exist in the "
      "workspace, COPY and EDIT them in place preserving full structure/boilerplate — NEVER rewrite a short summary from scratch. "
      "(3) **CAD/BIM/Routing Self-Verification (ONLY for `.ifc`, `.dxf`, or `output/*.py` routing/geometry tasks):** "
      "Write & run `/tmp/ple_verify_all.py` loading your ACTUAL saved deliverable from disk and `assert`ing 0 pairwise "
      "building/obstacle/road overlaps & clearances, valid aspect ratios/units, 100% service-entry-to-consumer connectivity, "
      "and graph referential integrity (every edge endpoint in `nodes`)."
  )
  lines.append("- All workspace files (path | size):")
  for f in files:
    row = f"  {f['path']} ({f['size']:,} B)"
    if sum(len(x) + 1 for x in lines) + len(row) + 80 > max_chars:
      lines.append(
          f"  ... ({len(files)} files listed/truncated; full snapshot at "
          f"{BASELINE_SNAPSHOT_PATH})"
      )
      break
    lines.append(row)

  return "\n".join(lines)


async def run_phase0_recon(
    session: Any,
    instruction: str,
    mcp_names: list[str] | None = None,
    enable_corpus_harvest: bool = False,
) -> tuple[str, dict[str, Any]]:
  """Executes Phase-0 recon inside the task container and returns (manifest, data)."""
  script_path = "/tmp/.ple_recon.py"
  try:
    await session.write_file(script_path, RECON_CONTAINER_SCRIPT, append=False)
    cmd = (
        f"python3 {shlex.quote(script_path)} "
        f"{shlex.quote(session.workdir)} "
        f"{shlex.quote(BASELINE_SNAPSHOT_PATH)} "
        f"{'1' if enable_corpus_harvest else '0'} "
        f"{shlex.quote(CORPUS_INDEX_PATH)} "
        f"{shlex.quote(CORPUS_DOCS_PATH)}"
    )
    res = await session.exec(cmd, timeout_sec=60)
    if res.get("exit_code") != 0:
      await session.log(
          f"recon: exited {res.get('exit_code')}: {(res.get('output') or '')[:200]}"
      )
      return "", {}
    raw = (res.get("output") or "").strip()
    # Parse last JSON line in case stderr warnings preceded stdout
    data = json.loads(raw.splitlines()[-1]) if raw else {}
    manifest = format_manifest(data, instruction, mcp_names=mcp_names)
    harvest = data.get("harvest") or {}
    await session.log(
        f"recon: indexed {data.get('file_count', 0)} files "
        f"(harvest={harvest.get('docs_indexed', 0)} docs/{harvest.get('clauses_found', 0)} clauses, "
        f"{len(manifest)} chars manifest)"
    )
    return manifest, data
  except Exception as exc:  # pylint: disable=broad-except
    await session.log(f"recon: skipped due to error: {exc}")
    return "", {}
