"""StarPilot Ford controller selection with standalone Stratosphere as an explicit 4th choice.

Preserves StarPilot's original per-vehicle defaults so installing stratosphere-ford never hijacks
existing BluePilot or StarPilot setups; users opt in to Stratosphere via Galaxy -> Ford Controller.
"""
from enum import IntEnum

from opendbc.car.ford.values import CAR, FORD_ANGLE_CARS, FordFlags
from openpilot.starpilot.saved_source import read_saved

KEY = "FordPrefLateralControl"
CHOICES = ("BluePilot Curvature", "BluePilot Angle", "StarPilot Controller", "Stratosphere")
TUNED_CARS = frozenset((CAR.FORD_MUSTANG_MACH_E_MK1, CAR.FORD_EXPLORER_MK6))
STRATOSPHERE_100HZ_BIT = 0x8000

_STRATOSPHERE_CACHE: dict[tuple[str, int], bool] = {}


class FordController(IntEnum):
  BLUEPILOT_CURVATURE = 0
  BLUEPILOT_ANGLE = 1
  STARPILOT = 2
  STRATOSPHERE = 3


def default_controller(cp):
  tuned = cp is not None and cp.brand == "ford" and cp.carFingerprint in TUNED_CARS
  return FordController.STARPILOT if tuned else FordController.BLUEPILOT_ANGLE


def read_controller(cp, params):
  raw, readable = read_saved(params, KEY, 16)
  if not readable:
    return None, raw, False
  selected = default_controller(cp) if raw in (None, b"0") else {
    b"1": FordController.BLUEPILOT_ANGLE,
    b"2": FordController.BLUEPILOT_CURVATURE,
    b"3": FordController.STARPILOT,
    b"4": FordController.STRATOSPHERE,
  }.get(raw)
  return selected, raw, True


def encoded_choice(label):
  return dict(zip(CHOICES, (b"2", b"1", b"3", b"4"), strict=True)).get(label)


def is_stratosphere_eligible(cp) -> bool:
  if cp is None or getattr(cp, "brand", "") != "ford":
    return False
  fp = str(getattr(cp, "carFingerprint", ""))
  if fp == CAR.FORD_TRANSIT_MK5 or (int(getattr(cp, "flags", 0)) & int(FordFlags.LKA_STEERING)):
    return False
  return fp in FORD_ANGLE_CARS


def stratosphere_selected(cp, params=None, *, refresh: bool = False) -> bool:
  """Cached startup check: True only for eligible Ford/Lincoln cars when Stratosphere is selected."""
  if not is_stratosphere_eligible(cp):
    return False
  cfgs = getattr(cp, "safetyConfigs", None)
  safety_param = int(cfgs[-1].safetyParam) if cfgs else 0
  if safety_param & STRATOSPHERE_100HZ_BIT:
    return True
  cache_key = (str(getattr(cp, "carFingerprint", "")), safety_param)
  if params is None and not refresh and cache_key in _STRATOSPHERE_CACHE:
    return _STRATOSPHERE_CACHE[cache_key]
  try:
    if params is None:
      from openpilot.common.params import Params
      params = Params()
    safe, safe_ok = read_saved(params, "SafeMode", 8)
    if not safe_ok or safe not in (None, b"0"):
      result = False
    else:
      choice, _, readable = read_controller(cp, params)
      result = bool(readable and choice == FordController.STRATOSPHERE)
  except Exception:
    result = False
  if params is not None or refresh:
    _STRATOSPHERE_CACHE[cache_key] = result
  return result


def clear_stratosphere_cache() -> None:
  _STRATOSPHERE_CACHE.clear()
