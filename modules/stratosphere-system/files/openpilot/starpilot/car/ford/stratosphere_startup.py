"""Startup CarParams and bit-15 100 Hz Panda safety latch for standalone Stratosphere mode."""
from __future__ import annotations

from opendbc.car.ford.aol import BP_LATERAL, STRATOSPHERE_100HZ
from opendbc.car.ford.values import CAR, FORD_CD6_CARS, FordFlags
from openpilot.starpilot.car.ford import zerog_prefs as _zerog_prefs
from openpilot.starpilot.car.ford.controller_selection import stratosphere_selected


def prepare_stratosphere_startup(cp, params, *, enabled: bool) -> None:
  """Apply Stratosphere CP calibration and 100 Hz CD6 bit-15 safetyParam only when Stratosphere is selected."""
  if cp is None or getattr(cp, "brand", "") != "ford" or not enabled:
    return
  if not stratosphere_selected(cp, params, refresh=True):
    return

  fp = str(getattr(cp, "carFingerprint", ""))
  flags = int(getattr(cp, "flags", 0))
  if flags & int(FordFlags.LKA_STEERING):
    return

  # Calibrated per-family actuator delay (system-ID across CD6, CAN-FD BOF, and Mach-E)
  if fp in FORD_CD6_CARS:
    cp.steerActuatorDelay = 0.24
  elif fp in (
    CAR.FORD_F_150_LIGHTNING_MK1,
    CAR.FORD_F_150_MK14,
    CAR.FORD_EXPEDITION_MK4,
    CAR.LINCOLN_NAVIGATOR_MK4,
    CAR.FORD_RANGER_MK2,
  ):
    cp.steerActuatorDelay = 0.08
  elif fp == CAR.FORD_MUSTANG_MACH_E_MK1:
    cp.steerActuatorDelay = 0.10

  # Calibrated longitudinal integral gains
  if fp == CAR.FORD_MUSTANG_MACH_E_MK1:
    cp.longitudinalTuning.kiBP = [0.]
    cp.longitudinalTuning.kiV = [0.3]
  elif fp == CAR.FORD_F_150_LIGHTNING_MK1:
    cp.longitudinalTuning.kiBP = [10., 20.]
    cp.longitudinalTuning.kiV = [0.42, 0.50]
  else:
    cp.longitudinalTuning.kiBP = [22., 32.]
    cp.longitudinalTuning.kiV = [0.35, 0.48]

  # Latch bit 15 (100 Hz CD6 safety) ONLY on classic CAN CD6 models when BP_LATERAL is already set
  if (fp in FORD_CD6_CARS and not (flags & int(FordFlags.CANFD)) and _zerog_prefs.cd6_100hz() and
      cp.safetyConfigs and (int(cp.safetyConfigs[-1].safetyParam) & BP_LATERAL)):
    cp.safetyConfigs[-1].safetyParam |= STRATOSPHERE_100HZ
