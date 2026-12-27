"""Stage 2 (M2): Anti-stub write guard, thrash breaker, and verified rollback manager."""

from __future__ import annotations

import json
import re
import shlex
from typing import Any

STUB_PATTERNS = re.compile(
    r"\b(TODO|TBD|FIXME|PLACEHOLDER|NOT_IMPLEMENTED)\b|\[INSERT[^\]]*\]", re.I
)
BEST_SNAPSHOT_DIR = "/tmp/.ple_best_snapshot"


def check_anti_stub_write(
    path: str,
    existing_size: int | None,
    new_content: str,
    append: bool = False,
) -> str | None:
  """Blocks replacing a populated deliverable (>=500 B) with an empty or stub payload."""
  if append or existing_size is None or existing_size < 500:
    return None
  stripped = new_content.strip()
  if len(stripped) < 80:
    return (
        f"[Anti-Stub Guard] Refused overwriting populated file `{path}` "
        f"({existing_size:,} bytes) with near-empty content ({len(stripped)} chars). "
        "Use edit_file or write the complete deliverable."
    )
  if len(stripped) < 300 and STUB_PATTERNS.search(stripped):
    return (
        f"[Anti-Stub Guard] Refused overwriting populated file `{path}` "
        f"({existing_size:,} bytes) with stub/placeholder text."
    )
  return None


class ThrashBreaker:
  """Prevents the Unverified Loop Paradox by stopping identical consecutive red rounds."""

  def __init__(self, max_rounds: int = 3, max_identical_reds: int = 2) -> None:
    self.max_rounds = max_rounds
    self.max_identical_reds = max_identical_reds
    self.rounds_used = 0
    self._last_sig: str | None = None
    self._same_count = 0

  def should_stop(self, defect_signature: str) -> tuple[bool, str]:
    """Records a failed probe signature and returns `(stop, reason)`."""
    self.rounds_used += 1
    if defect_signature == self._last_sig:
      self._same_count += 1
    else:
      self._last_sig = defect_signature
      self._same_count = 1
    if self._same_count >= self.max_identical_reds:
      return True, f"thrash_breaker: identical red report repeated {self._same_count}x"
    if self.rounds_used > self.max_rounds:
      return True, f"max_repair_rounds ({self.max_rounds}) reached"
    return False, ""


_SNAPSHOT_SAVE_SCRIPT = r"""
import json, os, shutil, sys
req = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.isfile(sys.argv[1]) else json.loads(sys.argv[1])
snap_dir = req["snap_dir"]
paths = req["paths"]
if os.path.exists(snap_dir):
    shutil.rmtree(snap_dir)
os.makedirs(snap_dir, exist_ok=True)
saved = []
for p in paths:
    if os.path.isfile(p):
        rel = p.lstrip("/")
        dst = os.path.join(snap_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(p, dst)
        saved.append(p)
with open(os.path.join(snap_dir, "_manifest.json"), "w", encoding="utf-8") as fh:
    json.dump({"saved": saved}, fh)
print(json.dumps({"saved": len(saved)}))
"""

_SNAPSHOT_RESTORE_SCRIPT = r"""
import json, os, shutil, sys
snap_dir = sys.argv[1]
mf = os.path.join(snap_dir, "_manifest.json")
if not os.path.isfile(mf):
    print(json.dumps({"restored": 0}))
    sys.exit(0)
saved = json.load(open(mf, encoding="utf-8")).get("saved", [])
restored = 0
for p in saved:
    src = os.path.join(snap_dir, p.lstrip("/"))
    if os.path.isfile(src):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copy2(src, p)
        restored += 1
print(json.dumps({"restored": restored}))
"""


class VerifiedRollbackManager:
  """Snapshots modified deliverables on best verified state and restores on regression."""

  def __init__(self, snap_dir: str = BEST_SNAPSHOT_DIR) -> None:
    self.snap_dir = snap_dir
    self.best_defect_count: int | None = None
    self.best_final_message: str = ""
    self.has_snapshot = False

  async def maybe_save(
      self,
      session: Any,
      defect_count: int,
      modified_paths: list[str],
      final_message: str,
  ) -> bool:
    """Saves deliverables if `defect_count` improves on (or equals 0 for) best state."""
    if not modified_paths:
      return False
    if self.best_defect_count is not None and defect_count > self.best_defect_count:
      return False
    payload = json.dumps({"snap_dir": self.snap_dir, "paths": modified_paths[:80]})
    script_path = "/tmp/.ple_snap_save.py"
    payload_path = "/tmp/.ple_snap_save.json"
    try:
      await session.write_file(script_path, _SNAPSHOT_SAVE_SCRIPT, append=False)
      await session.write_file(payload_path, payload, append=False)
      cmd = f"python3 {shlex.quote(script_path)} {shlex.quote(payload_path)}"
      res = await session.exec(cmd, timeout_sec=30)
      if res.get("exit_code") == 0:
        self.best_defect_count = defect_count
        self.best_final_message = final_message
        self.has_snapshot = True
        await session.log(
            f"rollback: saved verified snapshot (defects={defect_count}, files={len(modified_paths)})"
        )
        return True
    except Exception as exc:  # pylint: disable=broad-except
      await session.log(f"rollback: snapshot save failed: {exc}")
    return False

  async def maybe_restore(self, session: Any, current_defect_count: int) -> bool:
    """Restores best snapshot if current state regressed worse than saved best."""
    if (
        not self.has_snapshot
        or self.best_defect_count is None
        or current_defect_count <= self.best_defect_count
    ):
      return False
    script_path = "/tmp/.ple_snap_restore.py"
    try:
      await session.write_file(script_path, _SNAPSHOT_RESTORE_SCRIPT, append=False)
      cmd = f"python3 {shlex.quote(script_path)} {shlex.quote(self.snap_dir)}"
      res = await session.exec(cmd, timeout_sec=30)
      if res.get("exit_code") == 0:
        await session.log(
            f"rollback: restored best snapshot (defects {current_defect_count} -> {self.best_defect_count})"
        )
        return True
    except Exception as exc:  # pylint: disable=broad-except
      await session.log(f"rollback: restore failed: {exc}")
    return False
