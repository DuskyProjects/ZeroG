"""ZeroG module settings reader for stratosphere-ford (read once at startup, safe defaults when inactive)."""
from __future__ import annotations

MODULE_ID = "stratosphere-ford"

DEFAULTS = {
  "cd6_100hz": True,
  "ice_non_wot_envelope": True,
  "ev_regen_first": True,
  "manual_turn_coast": True,
  "aviator_autotune": True,
  "steering_feel_pct": 100,
}

_CACHE: dict[str, object] | None = None


def load_settings(*, refresh: bool = False) -> dict[str, object]:
  global _CACHE
  if _CACHE is not None and not refresh:
    return _CACHE
  raw: dict[str, object] = {}
  try:
    from openpilot.starpilot import zerog as _zerog
    loaded = (_zerog.module_settings("stratosphere-system", root=_zerog.ROOT) or _zerog.module_settings(MODULE_ID, root=_zerog.ROOT))
    if isinstance(loaded, dict):
      raw = dict(loaded)
  except Exception:
    raw = {}
  merged = dict(DEFAULTS)
  for key, default in DEFAULTS.items():
    val = raw.get(key)
    if isinstance(default, bool):
      if isinstance(val, bool):
        merged[key] = val
    elif isinstance(default, int):
      if type(val) is int:
        merged[key] = val
  _CACHE = merged
  return merged


def cd6_100hz() -> bool:
  return bool(load_settings()["cd6_100hz"])


def ice_non_wot_envelope() -> bool:
  return bool(load_settings()["ice_non_wot_envelope"])


def ev_regen_first() -> bool:
  return bool(load_settings()["ev_regen_first"])


def manual_turn_coast() -> bool:
  return bool(load_settings()["manual_turn_coast"])


def aviator_autotune() -> bool:
  return bool(load_settings()["aviator_autotune"])


def steering_feel_scale() -> float:
  pct = int(load_settings()["steering_feel_pct"])
  return max(0.88, min(1.12, pct / 100.0))
