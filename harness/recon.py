"""Stage 1 (M1): Zero-LLM Phase-0 workspace recon, authority precedence & baseline snapshot.

Runs a pure-stdlib Python script once inside the task container before Turn 1
(0 LLM tokens, <1s) to:
1. Snapshot existing file sizes & mtimes to `/tmp/.ple_baseline_snapshot.json`
   (enabling Stage 2 placeholder detection and verified rollback).
2. Inventory workspace files across `workdir` and `/filesystem` with document
   revision/authority priority flags (`AHJ > Addendum > RFI > IFC > Bid`).
3. Probe installed Python engineering packages & tools in the container.
"""

from __future__ import annotations

import json
import re
import shlex
from typing import Any

BASELINE_SNAPSHOT_PATH = "/tmp/.ple_baseline_snapshot.json"
MAX_MANIFEST_CHARS = 10_000

# Generic regex extracting explicit output/deliverable paths from task instructions
# (zero task-ID hardcoding).
_DELIVERABLE_PATH_RE = re.compile(
    r"(?:^|[\s`'\"(])((?:/(?:app|filesystem)/[^\s`'\"(),;]+|"
    r"(?:output|submission)/[^\s`'\"(),;]+)\."
    r"(?:zip|py|ifc|dxf|xlsx|xls|docx|pdf|csv|json|md|txt|yaml|yml|pptx))"
    r"(?=$|[\s`'\"(),;:.])",
    re.I,
)

# Pure stdlib container-side Phase-0 recon script.
RECON_CONTAINER_SCRIPT = r"""
import importlib.util, json, os, re, shutil, sys

workdir = sys.argv[1] if len(sys.argv) > 1 else "/app"
snapshot_path = sys.argv[2] if len(sys.argv) > 2 else "/tmp/.ple_baseline_snapshot.json"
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

out = {
    "roots": roots,
    "file_count": len(files),
    "files": files[:400],
    "truncated": len(files) > 400,
    "available_pkgs": available_pkgs,
    "available_bins": available_bins,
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
      "- **Obligations Ledger Rule:** As you inspect project files/MCP apps, maintain a single persistent "
      "`/tmp/obligations_ledger.md` listing EVERY governing requirement, code clause, table/figure requirement, "
      "and hard safety/drift/capacity limit (with exact `file:page` citation and units) so zero constraints are "
      "dropped across long trajectories or context compaction."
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
) -> tuple[str, dict[str, Any]]:
  """Executes Phase-0 recon inside the task container and returns (manifest, data)."""
  script_path = "/tmp/.ple_recon.py"
  try:
    await session.write_file(script_path, RECON_CONTAINER_SCRIPT, append=False)
    cmd = (
        f"python3 {shlex.quote(script_path)} "
        f"{shlex.quote(session.workdir)} "
        f"{shlex.quote(BASELINE_SNAPSHOT_PATH)}"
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
    await session.log(
        f"recon: indexed {data.get('file_count', 0)} files "
        f"({len(manifest)} chars manifest)"
    )
    return manifest, data
  except Exception as exc:  # pylint: disable=broad-except
    await session.log(f"recon: skipped due to error: {exc}")
    return "", {}
