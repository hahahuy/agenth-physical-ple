"""Stage 1 (M1): Binary/Office/Vision read guards & SHA-256 unchanged-file deduplication.

Prevents the agent from:
1. Dumping raw binary bytes (PDF, XLSX, DOCX, ZIP, IFC, DXF, images) into context.
2. Re-reading identical unchanged files repeatedly within the same compaction epoch.
"""

from __future__ import annotations

import hashlib
import posixpath

# Binary/rich-format extensions that should be parsed inside the task container
# via bash/python rather than raw `read_file`.
BINARY_HINTS: dict[str, str] = {
    ".pdf": (
        "PDF document — extract text via `pdftotext <path> -` or python `pypdf`/`fitz`/`pdfplumber`, "
        "or render specific pages as cropped PNGs (<=2048px) with `fitz`/`pdftoppm`."
    ),
    ".xlsx": (
        "Excel workbook — inspect sheets, formulas, and cached values via python `openpyxl` "
        "(check both `data_only=True` and `data_only=False`; recalculate via `libreoffice --headless --convert-to xlsx` in `/tmp`)."
    ),
    ".xls": "Legacy Excel file — inspect via `pandas` or convert via `libreoffice --headless` in `/tmp`.",
    ".docx": "Word document — extract paragraphs & tables via python `docx` (`python-docx`) or `zipfile` XML (`word/document.xml`).",
    ".pptx": "PowerPoint deck — extract slides via python `pptx` (`python-pptx`) or `zipfile` XML.",
    ".zip": "ZIP archive — list with `unzip -l <path>` or inspect members via python `zipfile`.",
    ".dxf": "AutoCAD DXF drawing — inspect layers, `$INSUNITS`, and entities via python `ezdxf` (or targeted text grep).",
    ".ifc": "IFC4 BIM model — inspect schema, units, and geometry via python `ifcopenshell` (or targeted grep for `IFCPROJECT`/`IFCUNITASSIGNMENT`).",
    ".step": "STEP 3D CAD file — inspect via python/CAD libraries inside container.",
    ".stp": "STEP 3D CAD file — inspect via python/CAD libraries inside container.",
    ".png": "Image file — inspect dimensions/metadata or crop regions via python `PIL` inside container.",
    ".jpg": "Image file — inspect dimensions/metadata or crop regions via python `PIL` inside container.",
    ".jpeg": "Image file — inspect dimensions/metadata or crop regions via python `PIL` inside container.",
    ".webp": "Image file — inspect dimensions/metadata or crop regions via python `PIL` inside container.",
    ".tif": "TIFF image — convert/crop via python `PIL` inside container.",
    ".tiff": "TIFF image — convert/crop via python `PIL` inside container.",
}


def check_binary_read_guard(path: str, size_bytes: int | None = None) -> str | None:
  """Returns an actionable refusal hint if `path` is a guarded binary/rich format."""
  ext = posixpath.splitext(path)[1].lower()
  if ext not in BINARY_HINTS:
    return None
  # Small plain-text STEP/DXF/IFC snippets can still be large binaries; guard them
  # unless under 20 KB where raw inspection is harmless.
  if ext in {".dxf", ".ifc", ".step", ".stp"} and size_bytes is not None and size_bytes <= 20_000:
    return None
  sz = f" ({size_bytes:,} bytes)" if size_bytes is not None else ""
  return (
      f"[Vision/Binary Guard] Refused raw read_file on `{path}`{sz}.\n"
      f"Guidance: {BINARY_HINTS[ext]}"
  )


class ReadDeduplicator:
  """Detects repeated reads of identical unchanged files within a compaction epoch."""

  def __init__(self, max_identical_reads: int = 2) -> None:
    self.max_identical_reads = max_identical_reads
    self._seen: dict[str, tuple[str, int]] = {}

  def reset(self) -> None:
    """Clears tracking after a context compaction boundary."""
    self._seen.clear()

  def invalidate(self, path: str) -> None:
    """Invalidates cache for `path` when written or edited."""
    self._seen.pop(path, None)

  def check_and_record(self, path: str, data: bytes) -> str | None:
    """Records `(sha256, count)` and returns a short dedup notice if read too often."""
    digest = hashlib.sha256(data).hexdigest()[:16]
    prev = self._seen.get(path)
    if prev and prev[0] == digest:
      count = prev[1] + 1
      self._seen[path] = (digest, count)
      if count > self.max_identical_reads:
        return (
            f"[Read Dedup] `{path}` is unchanged since your earlier read "
            f"(sha256={digest}, {len(data):,} bytes, read #{count}). "
            "Use your earlier notes or inspect a specific slice with `bash` (sed/python3)."
        )
    else:
      self._seen[path] = (digest, 1)
    return None
