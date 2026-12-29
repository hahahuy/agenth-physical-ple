"""Stage 1 (M1): Binary/Office/Vision read guards, bounded multimodal image loader,
and SHA-256 unchanged-file deduplication.

Prevents the agent from:
1. Dumping raw binary bytes (PDF, XLSX, DOCX, ZIP, IFC, DXF, images) via text `read_file`.
2. Re-reading identical unchanged files repeatedly within the same compaction epoch.

And enables bounded visual inspection of CAD/PDF drawing renders via `read_image`
(downscaled <=2048px, <=1.5 MiB base64 data URL, capped per compaction epoch).
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import shlex
from typing import Any

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"})
MAX_IMAGE_BYTES = 1_500_000

# Binary/rich-format extensions that should not be dumped via raw text `read_file`.
BINARY_HINTS: dict[str, str] = {
    ".pdf": (
        "PDF document — extract text via `pdftotext <path> -` or python `pypdf`/`fitz`/`pdfplumber`. "
        "For drawings/plans/diagrams, render a specific page to PNG (`pdftoppm -png -r 150 -f P -l P <pdf> /tmp/page`) "
        "and inspect it visually with `read_image`."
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
    ".png": "Image file — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
    ".jpg": "Image file — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
    ".jpeg": "Image file — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
    ".webp": "Image file — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
    ".tif": "TIFF image — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
    ".tiff": "TIFF image — call `read_image(path=...)` to inspect visually (auto-downscaled <=2048px).",
}

_IMAGE_PREP_SCRIPT = r"""
import base64, io, json, os, sys

path = sys.argv[1]
max_dim = int(sys.argv[2]) if len(sys.argv) > 2 else 2048
max_bytes = int(sys.argv[3]) if len(sys.argv) > 3 else 1500000

if not os.path.isfile(path):
    print(json.dumps({"ok": False, "error": f"file not found: {path}"}))
    sys.exit(0)

ext = os.path.splitext(path)[1].lower()
try:
    from PIL import Image
    with Image.open(path) as img:
        orig_w, orig_h = img.size
        if max(orig_w, orig_h) > max_dim:
            img.thumbnail((max_dim, max_dim))
        w, h = img.size
        # Prefer PNG for line drawings if small enough, else JPEG Q85->Q70
        buf = io.BytesIO()
        mime = "image/png"
        if ext == ".png" and orig_w * orig_h <= 2_500_000:
            img.save(buf, format="PNG", optimize=True)
            if buf.tell() > max_bytes:
                buf = io.BytesIO()
                rgb = img.convert("RGB")
                rgb.save(buf, format="JPEG", quality=82, optimize=True)
                mime = "image/jpeg"
        else:
            rgb = img.convert("RGB")
            rgb.save(buf, format="JPEG", quality=85, optimize=True)
            mime = "image/jpeg"
            if buf.tell() > max_bytes:
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=68, optimize=True)
        raw = buf.getvalue()
        if len(raw) > max_bytes:
            print(json.dumps({"ok": False, "error": f"downscaled image still exceeds {max_bytes} bytes ({len(raw)} bytes)"}))
            sys.exit(0)
        b64 = base64.b64encode(raw).decode("ascii")
        print(json.dumps({
            "ok": True, "mime": mime, "width": w, "height": h,
            "orig_width": orig_w, "orig_height": orig_h,
            "bytes": len(raw), "data_url": f"data:{mime};base64,{b64}",
        }))
except ImportError:
    raw = open(path, "rb").read()
    if len(raw) > max_bytes:
        print(json.dumps({"ok": False, "error": f"PIL unavailable and raw image exceeds {max_bytes} bytes ({len(raw)} bytes)"}))
        sys.exit(0)
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    b64 = base64.b64encode(raw).decode("ascii")
    print(json.dumps({"ok": True, "mime": mime, "width": 0, "height": 0, "orig_width": 0, "orig_height": 0, "bytes": len(raw), "data_url": f"data:{mime};base64,{b64}"}))
except Exception as exc:
    print(json.dumps({"ok": False, "error": str(exc)}))
"""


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


async def load_bounded_image(
    session: Any,
    resolved_path: str,
    max_dim: int = 2048,
    max_bytes: int = MAX_IMAGE_BYTES,
) -> tuple[str, str | None]:
  """Downscales & base64-encodes an image inside the task container.

  Returns `(status_text, data_url_or_None)`.
  """
  ext = posixpath.splitext(resolved_path)[1].lower()
  if ext not in IMAGE_EXTS:
    return (
        f"error: `{resolved_path}` is not a supported image ({', '.join(sorted(IMAGE_EXTS))}). "
        "For PDFs, render a page to PNG with `pdftoppm -png -r 150 -f P -l P <pdf> /tmp/page` first.",
        None,
    )
  script_path = "/tmp/.ple_img_prep.py"
  try:
    await session.write_file(script_path, _IMAGE_PREP_SCRIPT, append=False)
    cmd = (
        f"python3 {shlex.quote(script_path)} "
        f"{shlex.quote(resolved_path)} {int(max(256, min(max_dim, 2048)))} {int(max_bytes)}"
    )
    res = await session.exec(cmd, timeout_sec=30)
    raw_out = (res.get("output") or "").strip()
    data = json.loads(raw_out.splitlines()[-1]) if raw_out else {}
    if not data.get("ok"):
      return f"error: could not load image `{resolved_path}`: {data.get('error', 'unknown error')}", None
    dims = f"{data.get('width')}x{data.get('height')}" if data.get("width") else "raw"
    return (
        f"Loaded image `{resolved_path}` ({dims}, {data.get('bytes', 0):,} bytes, {data.get('mime')}). "
        "Inspect the attached image below.",
        str(data["data_url"]),
    )
  except Exception as exc:  # pylint: disable=broad-except
    return f"error: read_image failed on `{resolved_path}`: {exc}", None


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
