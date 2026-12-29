"""Stage 3 (M3): Single-Model Phased `reasoning_effort` & Graceful Effort Downgrade.

100% Stage-2 compliant: NEVER calls a second model ID (which returns HTTP 403).
Instead modulates `reasoning_effort` on the single declared model by task phase:
- `recon` (turns 0-1 initial workspace discovery): `"medium"`
- `solve` / `repair` / `audit`: full ceiling (`xhigh`/`high`/`max`). On Vertex Stage 2,
  `gemini-4-neon` and `gemini-4-hydrogen` default natively to `xhigh` when `reasoning_effort`
  is omitted; if an OpenAI-compat endpoint rejects explicit `xhigh` on a Gemini 4 model,
  dropping `reasoning_effort` (`{}`) preserves native `xhigh` instead of downgrading to `high`.
"""

from __future__ import annotations

import re

EFFORT_LADDER = ("max", "xhigh", "high", "medium", "low")
EFFORT_ERROR_RE = re.compile(
    r"reasoning[._]effort|thinking.?level|thinking_config|unsupported.{0,40}(xhigh|max|effort)",
    re.I,
)


def _is_native_xhigh_gemini(model_name: str) -> bool:
  m = (model_name or "").lower()
  return any(k in m for k in ("gemini-4-neon", "gemini-4-hydrogen", "gemini-helium"))


def downgrade_effort_on_error(
    current: dict[str, str],
    error_text: str,
    model_name: str = "",
) -> tuple[bool, dict[str, str]]:
  """Steps down or omits `reasoning_effort` on an unsupported-effort HTTP 400 error."""
  if not current or not EFFORT_ERROR_RE.search(error_text or ""):
    return False, current
  val = (current.get("reasoning_effort") or "").strip().lower()
  if val in {"max", "xhigh"}:
    # On Gemini 4 Neon/Hydrogen/Helium, omitting `reasoning_effort` preserves native Stage 2 xhigh!
    if _is_native_xhigh_gemini(model_name):
      return True, {}
    return True, {"reasoning_effort": "high"}
  if val == "high" and "thinking" in (error_text or "").lower():
    return True, {"reasoning_effort": "medium"}
  return True, {}


class PhasedEffortController:
  """Selects `reasoning_effort` per phase on the single declared model."""

  def __init__(
      self,
      base_effort: dict[str, str],
      enabled: bool = False,
      model_name: str = "",
  ) -> None:
    self.enabled = enabled
    self.model_name = model_name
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

  def _ceiling_dict(self) -> dict[str, str]:
    if not self._ceiling:
      return {}
    # On Stage 2 Vertex gateway, omitting reasoning_effort on Neon/Hydrogen/Helium uses native xhigh
    # cleanly without risking Chat Completions explicit-xhigh downgrade/400.
    if self._ceiling.lower() == "xhigh" and _is_native_xhigh_gemini(self.model_name):
      return {}
    return {"reasoning_effort": self._ceiling}

  def effort_for_next_call(self, is_summary: bool = False) -> dict[str, str]:
    """Returns the `reasoning_effort` dict for the next LLM call."""
    if not self._ceiling:
      return {}
    if not self.enabled:
      return self._ceiling_dict()
    if is_summary:
      return {"reasoning_effort": "low" if self._ceiling != "max" else "medium"}
    if self._in_repair_or_audit or self._has_written or self._turn >= 2:
      return self._ceiling_dict()
    # Turns 0-1 (initial workspace & document discovery): medium effort saves cost
    return {"reasoning_effort": "medium"}
