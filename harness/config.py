"""Typed configuration loader for Base Architecture A (`PLE_ENABLE_*` ablation flags)."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


@dataclass(frozen=True)
class HarnessConfig:
    model_name: str
    reasoning_effort: str
    max_output_tokens: int
    compact_at_tokens: int
    enable_recon: bool
    enable_vision_guard: bool
    enable_probe: bool
    enable_rollback: bool
    enable_eor_audit: bool
    enable_state_compact: bool
    enable_phased_effort: bool
    enable_corpus_harvest: bool = False
    enable_opt_polish: bool = False
    max_probe_repairs: int = 3
    max_audit_repairs: int = 1
    max_total_tokens: int = 94_000_000
    max_vision_images: int = 4

    @classmethod
    def from_env(cls) -> HarnessConfig:
        model = os.environ.get("MODEL_NAME", "")
        effort = os.environ.get("REASONING_EFFORT", "xhigh")
        return cls(
            model_name=model,
            reasoning_effort=effort,
            max_output_tokens=_env_int("MAX_OUTPUT_TOKENS", 65536),
            compact_at_tokens=_env_int("COMPACT_AT_TOKENS", 150000),
            enable_recon=_env_bool("PLE_ENABLE_RECON", False),
            enable_vision_guard=_env_bool("PLE_ENABLE_VISION_GUARD", False),
            enable_probe=_env_bool("PLE_ENABLE_PROBE", False),
            enable_rollback=_env_bool("PLE_ENABLE_ROLLBACK", False),
            enable_eor_audit=_env_bool("PLE_ENABLE_EOR_AUDIT", False),
            enable_state_compact=_env_bool("PLE_ENABLE_STATE_COMPACT", False),
            enable_phased_effort=_env_bool("PLE_ENABLE_PHASED_EFFORT", False),
            enable_corpus_harvest=_env_bool("PLE_ENABLE_CORPUS_HARVEST", False),
            enable_opt_polish=_env_bool("PLE_ENABLE_OPT_POLISH", False),
            max_probe_repairs=_env_int("PLE_MAX_PROBE_REPAIRS", 3),
            max_audit_repairs=_env_int("PLE_MAX_AUDIT_REPAIRS", 1),
            max_total_tokens=_env_int("PLE_MAX_TOTAL_TOKENS", 94_000_000),
            max_vision_images=_env_int("PLE_MAX_VISION_IMAGES", 4),
        )
