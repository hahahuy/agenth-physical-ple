"""Stage 3 (M3): Single-Model Phased `reasoning_effort` & Graceful Effort Downgrade.

100% Stage-2 compliant: NEVER calls a second model ID (which returns HTTP 403).
Instead modulates `reasoning_effort` on the single declared model by task phase:
- `recon` (early exploration / directory reads): `"medium"`
- `solve` / `repair` / `audit` (engineering math, writing, verification): base effort (`xhigh`/`high`/`max`)

Also handles Gemini `"Thinking level XHIGH is not supported"` HTTP 400 errors
gracefully by stepping down `xhigh -> high -> medium -> None`.
"""

from __future__ import annotations

import re

EFFORT_LADDER = ("max", "xhigh", "high", "medium", "low")
EFFORT_ERROR_RE = re.compile(
    r"reasoning[._]effort|thinking.?level|thinking_config|unsupported.{0,40}(xhigh|max|effort)",
    re.I,
)


def downgrade_effort_on_error(
    current: dict[str, str], error_text: str
) -> tuple[bool, dict[str, str]]:
  """Steps down `reasoning_effort` on an unsupported-effort HTTP 400 error."""
  if not current or not EFFORT_ERROR_RE.search(error_text or ""):
    return False, current
  val = (current.get("reasoning_effort") or "").strip().lower()
  if val in {"max", "xhigh"}:
    return True, {"reasoning_effort": "high"}
  if val == "high" and "thinking" in (error_text or "").lower():
    return True, {"reasoning_effort": "medium"}
  return True, {}


class PhasedEffortController:
  """Selects `reasoning_effort` per phase on the single declared model."""

  def __init__(self, base_effort: dict[str, str], enabled: bool = False) -> None:
    self.enabled = enabled
    self._ceiling: str | None = base_effort.get("reasoning_effort") if base_effort else None
    self._turn = 0
    self._has_written = False
    self._in_repair_or_audit = False

  def record_turn(self, called_tools: list[str]) -> None:
    """Updates phase state based on tool names called on the completed turn."""
    self._turn += 1
    if any(t in {"write_file", "edit_file"} for t in called_tools):
      self._has_written = True

  def enter_repair_or_audit(self) -> None:
    """Locks effort at full ceiling for probe repair rounds and EOR audit."""
    self._in_repair_or_audit = True

  def sync_ceiling(self, current_effort: dict[str, str]) -> None:
    """Reflects any server-enforced effort downgrade or drop."""
    self._ceiling = current_effort.get("reasoning_effort") if current_effort else None

  def effort_for_next_call(self, is_summary: bool = False) -> dict[str, str]:
    """Returns the `reasoning_effort` dict for the next LLM call."""
    if not self._ceiling:
      return {}
    if not self.enabled:
      return {"reasoning_effort": self._ceiling}
    if is_summary:
      return {"reasoning_effort": "low" if self._ceiling != "max" else "medium"}
    if self._in_repair_or_audit or self._has_written or self._turn >= 2:
      return {"reasoning_effort": self._ceiling}
    # Turns 0-1 (initial workspace & document discovery): medium effort saves cost
    return {"reasoning_effort": "medium"}
