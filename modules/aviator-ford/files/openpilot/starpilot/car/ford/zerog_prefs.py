"""ZeroG module settings reader for aviator-ford (read once at startup, safe fallback when inactive)."""
from __future__ import annotations

MODULE_ID = "aviator-ford"

DEFAULTS = {
  "stratosphere_enabled": True,
  "ice_non_wot_envelope": True,
  "ev_regen_first": True,
  "manual_turn_coast": True,
  "aviator_autotune": True,
  "steering_feel_pct": 100,
  "angle_smoothing_pct": 40,
}

_CACHE: dict[str, object] | None = None


def load_settings(*, refresh: bool = False) -> dict[str, object]:
  global _CACHE
  if _CACHE is not None and not refresh:
    return _CACHE
  raw: dict[str, object] = {}
  try:
    from openpilot.starpilot import zerog as _zerog
    loaded = _zerog.module_settings(MODULE_ID, root=_zerog.ROOT)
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


def stratosphere_enabled() -> bool:
  return bool(load_settings()["stratosphere_enabled"])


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


def angle_smoothing() -> tuple[bool, float]:
  pct = max(0, min(100, int(load_settings()["angle_smoothing_pct"])))
  if pct <= 0:
    return False, 1.0
  return True, round(1.0 + 1.5 * (pct / 100.0), 3)
