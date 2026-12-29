"""Stage 2 (M2): Conditional fresh-context cold-read EOR (Engineer-of-Record) Auditor.

Fires ONLY when:
1. `PLE_ENABLE_EOR_AUDIT=1`
2. Zero-token deterministic `probe.py` has already PASSED (`0` blocking defects)
3. Sufficient time remains (`>= 300s`)
4. Task is non-trivial (instruction >= 250 chars, modified deliverable >= 500B,
   or corpus has >= 4 files)

Runs a strictly read-only, tight fresh-context pass (max 4 turns, read-only
`bash` + `read_file`) to catch hard engineering/code constraint violations (`G = 0`),
missed governing addenda/register rows, incomplete connectivity/depth, and unit errors.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

AUDITOR_SYSTEM = """You are an independent, read-only Principal Engineer-of-Record (EOR) auditing a colleague's engineering deliverables inside a Linux container ({workdir}).
Do NOT modify or create any files. Use only read-only checks (`read_file` or read-only `bash` inspection scripts).

Audit strictly for HARD-GATE failures (G = 0) that would cap or zero the score:
1. Governing revision/addendum/AHJ/RFI requirements missed or contradicted, and completeness of any compliance/constraint register against `/tmp/.ple_corpus_index.md` and `/tmp/obligations_ledger.md` (if present).
2. Hard safety, capacity, clearance, drift/deflection, 3D clash (=0), 100% endpoint/row connectivity, graph schema integrity (all edge endpoints exist in nodes), or code limits — ALWAYS recompute at least one governing quantitative check independently from the actual saved deliverable files (never trust the worker's summary!).
3. Unit conversion errors (SI vs US Customary/Imperial, 1000x mm/m, kW/kVA) or cross-file numerical disagreements (schedule vs drawing vs memo vs PDF).
4. Missing required sections, tables, layers, sheets, thin/abbreviated specification sections, or wrong deliverable paths.

STRICT VERDICT RULE:
- If ANY automated check prints `False`, fails, shows unserved endpoints/clashes/missing required sections/register gaps, or reveals a violated limit or cross-file mismatch, you MUST reply starting with `BLOCKING_DEFECTS:` followed by a concise numbered list of concrete, verified defects (with exact file paths & numbers). NEVER return `AUDIT_PASS` when any check failed or returned `False`.
- ONLY if EVERY hard requirement holds with zero discrepancies, reply with the exact single token:
AUDIT_PASS"""

PASS_RE = re.compile(r"(?:^|\n)\s*\*{0,2}AUDIT_PASS\*{0,2}\s*(?:$|\n)", re.I)
DEFECT_RE = re.compile(r"BLOCKING_DEFECTS\s*:", re.I)


@dataclass
class AuditVerdict:
  passed: bool
  defects_text: str = ""
  skipped_reason: str = ""


def should_run_auditor(
    instruction: str,
    probe_passed: bool,
    modified_count: int,
    time_left_sec: float | None,
    min_time_sec: float = 300.0,
    max_modified_bytes: int = 0,
    corpus_file_count: int = 0,
) -> tuple[bool, str]:
  """Decides whether to spend tokens on a conditional cold-read EOR audit."""
  if not probe_passed:
    return False, "probe_failed"
  if modified_count == 0:
    return False, "no_modified_deliverables"
  # Skip only truly trivial smoke/MCP checks (short prompt + tiny output + tiny workspace)
  is_nontrivial = (
      len((instruction or "").strip()) >= 250
      or max_modified_bytes >= 500
      or corpus_file_count >= 4
  )
  if not is_nontrivial:
    return False, "trivial_instruction"
  if time_left_sec is not None and time_left_sec < min_time_sec:
    return False, f"low_time ({int(time_left_sec)}s < {int(min_time_sec)}s)"
  return True, ""


def parse_audit_verdict(text: str) -> AuditVerdict:
  """Parses auditor reply cleanly through optional markdown formatting."""
  cleaned = (text or "").strip()
  if not cleaned:
    return AuditVerdict(passed=True, skipped_reason="empty_auditor_reply")
  if DEFECT_RE.search(cleaned):
    return AuditVerdict(passed=False, defects_text=cleaned)
  if PASS_RE.search(cleaned):
    return AuditVerdict(passed=True)
  # Ambiguous response without explicit BLOCKING_DEFECTS: don't trigger blind churn
  return AuditVerdict(passed=True, skipped_reason="no_explicit_blocking_defects")


def build_auditor_prompt(
    instruction: str,
    checked_paths: list[str],
    modified_files: list[dict[str, Any]],
    worker_summary: str,
) -> str:
  """Builds a compact, token-efficient fresh-context digest for the EOR auditor."""
  mod_lines = [
      f"- {m['path']} ({m.get('size', 0):,} B)" for m in modified_files[:30]
  ]
  return (
      "### Task Instruction\n"
      f"{instruction[:12000]}\n\n"
      "### Deterministic Pre-Check Digest (PASSED)\n"
      f"Checked deliverables: {', '.join(checked_paths[:20]) or '(none)'}\n"
      "Modified files:\n"
      + ("\n".join(mod_lines) if mod_lines else "(none)")
      + "\n\n### Worker Summary\n"
      f"{worker_summary[:3500]}\n\n"
      "Perform targeted read-only verification on the deliverables (at most 3 tool calls; "
      "combine checks into one Python script where possible), "
      "then return `AUDIT_PASS` or `BLOCKING_DEFECTS:`."
  )


async def run_conditional_eor_audit(
    agent: Any,
    instruction: str,
    checked_paths: list[str],
    modified_files: list[dict[str, Any]],
    worker_summary: str,
    max_turns: int = 4,
) -> AuditVerdict:
  """Runs a bounded fresh-context read-only EOR audit reusing `agent.stream`."""
  read_only_tools = [
      t for t in agent.tools if t.get("function", {}).get("name") in {"bash", "read_file"}
  ]
  audit_messages: list[dict[str, Any]] = [
      {"role": "system", "content": AUDITOR_SYSTEM.format(workdir=agent.session.workdir)},
      {
          "role": "user",
          "content": build_auditor_prompt(
              instruction, checked_paths, modified_files, worker_summary
          ),
      },
  ]

  saved_tools = agent.tools
  try:
    agent.tools = read_only_tools
    for turn in range(max_turns):
      tool_choice = "none" if turn == max_turns - 1 else "auto"
      if tool_choice == "none":
        audit_messages.append({
            "role": "user",
            "content": "Final turn: reply now with `AUDIT_PASS` or `BLOCKING_DEFECTS:`.",
        })
      reply = await agent.stream(
          audit_messages, tool_choice=tool_choice, reserve=agent.finish_margin
      )
      await agent.report(reply)
      if reply.finish == "length":
        # Discard truncated turn before appending so cut-off tool_calls or verdicts never corrupt history.
        if tool_choice == "none" or turn == max_turns - 1:
          await agent.session.log("auditor: skipped on final-turn length cutoff")
          return AuditVerdict(passed=True, skipped_reason="length_cutoff")
        audit_messages.append({
            "role": "user",
            "content": (
                "Previous auditor turn hit the output token ceiling and was discarded. "
                "Reissue a concise inspection call or return `AUDIT_PASS` / `BLOCKING_DEFECTS:`."
            ),
        })
        continue
      if reply.text or reply.calls:
        audit_messages.append(reply.message())
      if not reply.calls:
        verdict = parse_audit_verdict(reply.text)
        await agent.session.log(
            f"auditor: passed={verdict.passed} reason={verdict.skipped_reason or 'verdict'}"
        )
        return verdict
      for call in reply.calls.values():
        try:
          args = json.loads(call["arguments"]) if call["arguments"] else {}
        except json.JSONDecodeError:
          args = {}
        name = call["name"]
        if name not in {"bash", "read_file"}:
          result = f"error: read-only auditor cannot call {name}"
        else:
          result = await agent.run_tool(name, args)
        audit_messages.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "content": result[:8000],
        })
    return AuditVerdict(passed=True, skipped_reason="max_turns_reached")
  except Exception as exc:  # pylint: disable=broad-except
    await agent.session.log(f"auditor: skipped on error: {exc}")
    return AuditVerdict(passed=True, skipped_reason=f"error: {exc}")
  finally:
    agent.tools = saved_tools
