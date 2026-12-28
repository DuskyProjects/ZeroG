"""Standalone Stratosphere Longitudinal control helpers for Ford & Lincoln platforms.

Active only when Stratosphere is selected in Galaxy -> Ford Controller. BluePilot and StarPilot
selections bypass this module and execute stock StarPilot longitudinal behavior verbatim.
"""
from __future__ import annotations

import math
import numpy as np

from opendbc.car import ACCEL_MAX_TAKEOFF, DT_CTRL
from opendbc.car.ford.values import CAR, CarControllerParams, FORD_ANGLE_CARS, FORD_CD6_CARS, FORD_EV_CARS

FORD_10SPEED_ICE_CARS = FORD_CD6_CARS | frozenset({
  CAR.FORD_F_150_MK14,
  CAR.FORD_EXPEDITION_MK4,
  CAR.LINCOLN_NAVIGATOR_MK4,
  CAR.FORD_RANGER_MK2,
})

EV_DECEL_ON = -0.45
EV_DECEL_OFF = -0.35
EV_PRPL_MIN = -2.0


def stratosphere_pid_accel_limits(CP, current_speed: float, cruise_speed: float, *, faster_takeoffs: bool = False):
  """Natural Ford ICE non-WOT takeoff ceiling plus smooth near-cruise taper for exact set-speed hold."""
  ev_takeoff = faster_takeoffs and CP.carFingerprint in FORD_EV_CARS
  max_accel = (float(np.interp(current_speed, [5., 10.], [ACCEL_MAX_TAKEOFF, CarControllerParams.ACCEL_MAX]))
               if ev_takeoff else CarControllerParams.ACCEL_MAX)
  accel_max_vals = [max_accel, 0.2]
  accel_max_bp = [cruise_speed - 2., cruise_speed]
  return CarControllerParams.ACCEL_MIN, np.interp(current_speed, accel_max_bp, accel_max_vals)


class StratosphereEvDecelRequest:
  """Lightning-only split EvDecelRequest with uphill stop guard (Issue #41 Mach-E isolation)."""

  def __init__(self) -> None:
    self.active = False

  def update(
    self,
    accel_pitch_compensated: float,
    *,
    coast_allowed: bool,
    brake_request: bool,
    long_active: bool,
    accel: float | None = None,
  ) -> bool:
    effective = min(accel_pitch_compensated, accel) if accel is not None else accel_pitch_compensated
    if not long_active:
      self.active = False
    elif not coast_allowed:
      self.active = brake_request
    elif effective > EV_DECEL_OFF:
      self.active = False
    elif effective < EV_DECEL_ON:
      self.active = True
    return self.active


def apply_stratosphere_creep_compensation(
  accel: float, v_ego: float, car_fingerprint: str, *, standstill: bool, stopping: bool,
) -> float:
  if car_fingerprint in (CAR.FORD_MUSTANG_MACH_E_MK1, CAR.FORD_F_150_LIGHTNING_MK1) and not (standstill and stopping):
    return accel
  if car_fingerprint in FORD_10SPEED_ICE_CARS:
    if stopping:
      creep_accel = 0.60 if standstill else float(np.interp(v_ego, [0.20, 0.50, 2.0], [0.60, 0.20, 0.0]))
      fade_hi = 0.20 if (standstill or v_ego <= 0.20) else 0.10
      creep_accel = float(np.interp(accel, [0.0, fade_hi], [creep_accel, 0.0]))
      return float(accel - creep_accel)
    brake_fade = float(np.interp(accel, [-0.80, -0.30], [0.0, 1.0]))
    creep_accel = float(np.interp(v_ego, [0.0, 0.50, 2.0], [0.20 + 0.25 * brake_fade, 0.20, 0.0]))
    creep_accel = float(np.interp(accel, [0.0, 0.10], [creep_accel, 0.0]))
    return float(accel - creep_accel)
  creep_accel = np.interp(v_ego, [1., 3.], [0.6, 0.])
  creep_accel = np.interp(accel, [0., 0.2], [creep_accel, 0.])
  return float(accel - creep_accel)


def apply_stratosphere_standstill_breakaway_gas(
  gas: float,
  accel: float,
  raw_accel: float,
  car_fingerprint: str,
  *,
  long_active: bool,
  stopping: bool,
  standstill: bool,
  brake_pressed: bool,
  gas_pressed: bool,
  fcw_active: bool,
  lead_one=None,
  lead_two=None,
  radar_valid: bool = True,
  accel_max: float = CarControllerParams.ACCEL_MAX,
) -> tuple[float, float]:
  is_ford_ev = car_fingerprint in FORD_EV_CARS
  if ((car_fingerprint not in FORD_10SPEED_ICE_CARS and not is_ford_ev) or not long_active or stopping or not standstill or
      brake_pressed or gas_pressed or fcw_active or not radar_valid or
      not math.isfinite(raw_accel) or raw_accel < 0.30):
    return float(gas), float(accel)
  if lead_one is not None:
    d_rel = float(lead_one[0])
    v_lead = float(lead_one[2]) if len(lead_one) >= 3 else 0.0
    if not math.isfinite(d_rel) or not math.isfinite(v_lead) or d_rel < 3.5 or (v_lead < 0.45 and d_rel < 8.0):
      return float(gas), float(accel)
  if lead_two is not None:
    d_rel2 = float(lead_two[0])
    v_lead2 = float(lead_two[2]) if len(lead_two) >= 3 else 0.0
    if not math.isfinite(d_rel2) or not math.isfinite(v_lead2) or d_rel2 < 3.5 or (v_lead2 < 0.45 and d_rel2 < 8.0):
      return float(gas), float(accel)
  if is_ford_ev:
    breakaway = min(float(accel_max), float(np.interp(raw_accel, [0.30, 1.20], [0.45, 0.72])))
  else:
    breakaway = min(float(accel_max), float(np.interp(raw_accel, [0.30, 1.20], [0.55, 0.85])))
    if lead_one is not None and float(lead_one[0]) < 8.0 and (len(lead_one) < 3 or float(lead_one[2]) < 2.0):
      breakaway = min(breakaway, 0.55)
  return float(max(gas, breakaway)), float(max(accel, 0.05))


def apply_stratosphere_ice_launch_slew(
  gas: float,
  gas_last: float,
  v_ego: float,
  car_fingerprint: str,
  *,
  long_active: bool,
  stopping: bool,
  standstill: bool,
  gas_pressed: bool,
  brake_pressed: bool,
  dt: float = CarControllerParams.ACC_CONTROL_STEP * DT_CTRL,
) -> tuple[float, float]:
  if (car_fingerprint not in FORD_10SPEED_ICE_CARS or not long_active or stopping or
      gas_pressed or brake_pressed or not math.isfinite(gas) or not math.isfinite(v_ego)):
    return float(gas), 0.0
  if standstill:
    capped = min(float(gas), 0.95) if gas > 0.0 else float(gas)
    return capped, min(max(capped, 0.0), 0.60)
  if gas <= 0.0:
    return float(gas), 0.0
  if v_ego >= 6.0:
    return float(gas), float(gas)
  max_jerk = float(np.interp(v_ego, [0.0, 3.5, 6.0], [1.8, 2.4, 3.2]))
  base = max(0.0, float(gas_last)) if math.isfinite(gas_last) else 0.0
  slewed = min(float(gas), base + max_jerk * max(dt, 1e-3))
  return slewed, slewed


def apply_stratosphere_ev_standstill_launch_slew(
  gas: float,
  gas_last: float,
  v_ego: float,
  car_fingerprint: str,
  *,
  long_active: bool,
  stopping: bool,
  standstill: bool,
  gas_pressed: bool,
  brake_pressed: bool,
  dt: float = CarControllerParams.ACC_CONTROL_STEP * DT_CTRL,
) -> tuple[float, float]:
  if (car_fingerprint not in FORD_EV_CARS or not long_active or stopping or
      gas_pressed or brake_pressed or not math.isfinite(gas) or not math.isfinite(v_ego)):
    return float(gas), 0.0
  if standstill:
    capped = min(float(gas), 1.00) if gas > 0.0 else float(gas)
    return capped, min(max(capped, 0.0), 0.72)
  if gas <= 0.0:
    return float(gas), 0.0
  if v_ego >= 3.5:
    return float(gas), float(gas)
  max_jerk = float(np.interp(v_ego, [0.0, 2.0, 3.5], [3.2, 4.0, 5.0]))
  base = max(0.0, float(gas_last)) if math.isfinite(gas_last) else 0.0
  slewed = min(float(gas), base + max_jerk * max(dt, 1e-3))
  return slewed, slewed


class StratosphereEpsTurnCoastGuard:
  APPROACH_CONFIRM_S = 0.12
  RAMP_OUT_S = 0.22
  HOLD_RELEASE_S = 0.40
  RAMP_BACK_S = 0.25
  MIN_SPEED_MPS = 7.0
  MIN_CURVATURE = 0.0020

  def __init__(self) -> None:
    self.reset()

  def reset(self) -> None:
    self._approach_s = 0.0
    self._hold_s = 0.0
    self._ramp_out_s = 0.0
    self._ramp_s = 0.0

  @property
  def coasting(self) -> bool:
    return self._hold_s > 0.0

  def update(
    self,
    gas: float,
    v_ego: float,
    desired_curvature: float,
    lat_ctl_lim_stat: int,
    car_fingerprint: str,
    *,
    lat_active: bool,
    long_active: bool,
    stopping: bool,
    gas_pressed: bool,
    brake_pressed: bool,
    steering_pressed: bool,
    dt: float = CarControllerParams.ACC_CONTROL_STEP * DT_CTRL,
  ) -> float:
    if (car_fingerprint not in FORD_ANGLE_CARS or not lat_active or not long_active or stopping or
        gas_pressed or brake_pressed or steering_pressed or not math.isfinite(gas) or
        not math.isfinite(v_ego) or not math.isfinite(desired_curvature)):
      self.reset()
      return float(gas)

    in_turn = v_ego >= self.MIN_SPEED_MPS and abs(desired_curvature) >= self.MIN_CURVATURE
    was_coasting = self._hold_s > 0.0
    if in_turn and lat_ctl_lim_stat == 2:
      self._approach_s = self.APPROACH_CONFIRM_S
      self._hold_s = self.HOLD_RELEASE_S
      self._ramp_out_s = 0.0
      self._ramp_s = 0.0
    elif in_turn and lat_ctl_lim_stat == 1:
      self._approach_s += dt
      if self._approach_s >= self.APPROACH_CONFIRM_S:
        if not was_coasting:
          self._ramp_out_s = self.RAMP_OUT_S if car_fingerprint in FORD_EV_CARS else 0.0
        self._hold_s = self.HOLD_RELEASE_S
        self._ramp_s = 0.0
    else:
      self._approach_s = max(0.0, self._approach_s - 2.0 * dt)
      if self._hold_s > 0.0:
        decay_dt = (0.5 * dt) if (in_turn and car_fingerprint in FORD_EV_CARS) else dt
        self._hold_s = max(0.0, self._hold_s - decay_dt)
        if self._hold_s <= 0.0 and was_coasting:
          self._ramp_out_s = 0.0
          self._ramp_s = self.RAMP_BACK_S

    if self._hold_s > 0.0 and gas > 0.0:
      if self._ramp_out_s > 0.0:
        self._ramp_out_s = max(0.0, self._ramp_out_s - dt)
        frac = max(0.0, min(1.0, self._ramp_out_s / self.RAMP_OUT_S))
        if frac > 0.05:
          return float(gas) * frac
      return float(CarControllerParams.INACTIVE_GAS)
    if self._ramp_s > 0.0:
      self._ramp_s = max(0.0, self._ramp_s - dt)
      if gas > 0.0:
        frac = 1.0 - (self._ramp_s / self.RAMP_BACK_S)
        return float(gas) * max(0.0, min(1.0, frac))
    return float(gas)


class StratosphereManualTurnCoastGuard:
  ENGAGE_ANGLE_DEG = 35.0
  RELEASE_ANGLE_DEG = 25.0
  AUTO_ANGLE_DEG = 55.0
  MAX_SPEED_MPS = 18.0
  RELEASE_SPEED_MPS = 19.0
  RAMP_OUT_S = 0.14
  RAMP_BACK_S = 0.35

  def __init__(self) -> None:
    self.reset()

  def reset(self) -> None:
    self._active = False
    self._ramp_out_s = 0.0
    self._ramp_back_s = 0.0

  @property
  def coasting(self) -> bool:
    return self._active

  def update(
    self,
    gas: float,
    v_ego: float,
    steering_angle_deg: float,
    car_fingerprint: str,
    *,
    long_active: bool,
    stopping: bool,
    fcw: bool,
    gas_pressed: bool,
    brake_pressed: bool,
    steering_pressed: bool,
    blinker: bool,
    dt: float = CarControllerParams.ACC_CONTROL_STEP * DT_CTRL,
  ) -> tuple[float, bool]:
    if (car_fingerprint not in FORD_ANGLE_CARS or not long_active or stopping or fcw or
        gas_pressed or brake_pressed or not math.isfinite(gas) or not math.isfinite(v_ego) or
        not math.isfinite(steering_angle_deg)):
      self.reset()
      return float(gas), False

    abs_ang = abs(float(steering_angle_deg))
    was_active = self._active
    if not self._active:
      if (0.0 <= v_ego < self.MAX_SPEED_MPS and abs_ang >= self.ENGAGE_ANGLE_DEG and
          (steering_pressed or blinker or abs_ang >= self.AUTO_ANGLE_DEG)):
        self._active = True
        self._ramp_out_s = self.RAMP_OUT_S if gas > 0.0 else 0.0
        self._ramp_back_s = 0.0
    else:
      if abs_ang < self.RELEASE_ANGLE_DEG or v_ego >= self.RELEASE_SPEED_MPS:
        self._active = False
        self._ramp_out_s = 0.0
        self._ramp_back_s = self.RAMP_BACK_S

    if self._active:
      if gas > 0.0 and self._ramp_out_s > 0.0:
        self._ramp_out_s = max(0.0, self._ramp_out_s - dt)
        frac = max(0.0, min(1.0, self._ramp_out_s / self.RAMP_OUT_S))
        if frac > 0.05:
          return float(gas) * frac, True
      return float(CarControllerParams.INACTIVE_GAS), True

    if was_active:
      self._ramp_back_s = self.RAMP_BACK_S
    if self._ramp_back_s > 0.0:
      self._ramp_back_s = max(0.0, self._ramp_back_s - dt)
      if gas > 0.0:
        frac = 1.0 - (self._ramp_back_s / self.RAMP_BACK_S)
        return float(gas) * max(0.0, min(1.0, frac)), False
    return float(gas), False


def apply_stratosphere_brake_rate_limit(
  accel: float, gas: float, accel_last: float, v_ego: float, car_fingerprint: str,
  *, stopping: bool, standstill: bool, fcw: bool, ev_regen_first: bool = True,
) -> tuple[float, float]:
  if fcw and (v_ego >= 2.0 or accel <= -1.8):
    return float(accel), float(gas)
  dt = CarControllerParams.ACC_CONTROL_STEP * DT_CTRL
  mild_braking = (-1.0 < gas < 0.0 and v_ego >= 5.0 and not (stopping or standstill))
  is_ev = car_fingerprint in FORD_EV_CARS
  ev_regen_entry = (
    is_ev and ev_regen_first and -1.85 < accel < 0.0 and
    accel_last > CarControllerParams.MIN_GAS and v_ego >= 3.5 and not (stopping or standstill)
  )
  if ev_regen_entry:
    accel = max(accel, min(accel_last, 0.0) - 1.8 * dt)
    gas = accel
  elif mild_braking:
    accel = max(accel, min(accel_last, 0.0) - 2.0 * dt)
    gas = accel
  elif accel < 0.0:
    if is_ev and not (stopping or standstill):
      jerk_limit = float(np.interp(-accel, [0.5, 1.5, 1.85, 2.5], [2.0, 2.6, 3.2, 14.0]))
    else:
      jerk_limit = float(np.interp(-accel, [1.2, 1.8, 2.5], [3.5, 6.0, 14.0]))
    accel = max(accel, min(accel_last, 0.0) - jerk_limit * dt)
    if is_ev and stopping and not standstill and accel_last < 0.0 and accel > accel_last:
      accel = min(accel, accel_last + 1.5 * dt)
  else:
    accel = max(accel, accel_last - 3.5 * dt)
  return float(accel), float(gas)
