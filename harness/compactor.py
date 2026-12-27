"""Stage 3 (M3): Append-Only Prefix Invariant & State-Preserving Engineering Compaction.

Addresses two wire-level failure modes measured on live PLE Harbor telemetry:
1. Mid-history in-place truncation destroys KV/prefix cache reuse (95% -> 62-75%).
   Solution: offload oversized bash outputs (>4,000 chars) AT CREATION TIME to
   `/tmp/.ple_obs/obs_<seq>.txt` so `messages[]` stays strictly append-only until
   a single clean compaction boundary at `140k-160k` tokens.
2. Generic prose summaries cause information amnesia on numerical specs & codes.
   Solution: compact into a 4-section Structured Engineering State Ledger.
"""

from __future__ import annotations

from typing import Any

OBS_DIR = "/tmp/.ple_obs"
BASH_OFFLOAD_CHARS = 4_000
BASH_HEAD_CHARS = 1_800
BASH_TAIL_CHARS = 1_400

STRUCTURED_SUMMARY_PROMPT = """The conversation reached its active-context budget and earlier turns will be removed.
Write a dense, lossless **Structured Engineering State Ledger** so work continues with ZERO information amnesia:

1. **Verified Numerical & Specification Ledger:** Exact extracted parameters, load cases, dimensions, material properties, capacities, tolerances, code clauses (ASCE/AISC/NEC/ASHRAE/NFPA/etc.), and their verbatim source (`file:page` or `sheet!cell`). Preserve exact units!
2. **Evidence Coverage Map:** Which workspace files, drawing sheets, spreadsheets, and MCP tools have ALREADY been inspected (including confirmed irrelevant files) versus which remain unread.
3. **Active Hard Constraints & Revision Precedence (G = 1):** Every non-negotiable safety, clearance, clash, code, or revision-override rule (`AHJ > Addendum > RFI > IFC > Bid`) that MUST hold in the final deliverable. Cite `/tmp/obligations_ledger.md` if present and carry forward any unrecorded obligations verbatim.
4. **Deliverable State & Next Deterministic Actions:** Exact container paths of every deliverable file created or modified so far, what checks passed/failed, and the exact next steps to complete and verify before finishing.

Be concise, exact, and factual—never round or drop units."""


class CreationTimeOffloader:
  """Offloads bulky bash outputs at creation time to preserve Append-Only prefixes."""

  def __init__(
      self,
      threshold_chars: int = BASH_OFFLOAD_CHARS,
      head_chars: int = BASH_HEAD_CHARS,
      tail_chars: int = BASH_TAIL_CHARS,
      obs_dir: str = OBS_DIR,
  ) -> None:
    self.threshold_chars = threshold_chars
    self.head_chars = head_chars
    self.tail_chars = tail_chars
    self.obs_dir = obs_dir
    self._seq = 0

  async def maybe_offload(self, session: Any, output: str) -> str:
    """Writes long bash output to `/tmp/.ple_obs/obs_<n>.txt` and returns preview."""
    if len(output) <= self.threshold_chars:
      return output
    self._seq += 1
    path = f"{self.obs_dir}/obs_{self._seq:03d}.txt"
    try:
      await session.write_file(path, output, append=False)
      omitted = len(output) - self.head_chars - self.tail_chars
      return (
          f"{output[:self.head_chars]}\n"
          f"[... {omitted:,} chars offloaded at creation time to `{path}` "
          f"(inspect slices via bash/sed/python3 without re-running) ...]\n"
          f"{output[-self.tail_chars:]}"
      )
    except Exception:  # pylint: disable=broad-except
      # Fallback cleanly to head+tail truncation without crashing tool call
      omitted = len(output) - self.head_chars - self.tail_chars
      return (
          f"{output[:self.head_chars]}\n"
          f"[... {omitted:,} chars omitted ...]\n"
          f"{output[-self.tail_chars:]}"
      )
