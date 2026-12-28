"""Standalone Stratosphere Lateral runtime for Ford & Lincoln angle-steering platforms.

Owns its own dt-aware HumanTurnDetector, 8-field StratosphereLateralResult (including CD6
LatCtlRng_L_Max), direct 0x3D3 / 0x3D6 / 0x3CA CAN packing, native curvature bounds tracking,
and 100 Hz CD6 / 20 Hz non-CD6 cadence dispatch with zero dependency on BluePilot's strategy classes.
"""
from __future__ import annotations

from collections import deque
import math
from typing import NamedTuple
import numpy as np

from opendbc.car import DT_CTRL, structs
from opendbc.car.ford.aol import STRATOSPHERE_100HZ, qualified as qualified_aol
from opendbc.car.ford.fordcan import CanBus
from opendbc.car.ford.values import CAR, CarControllerParams, FordFlags

LKA_ANGLE_MODE_BYTE = 4
LKA_ANGLE_MODE_MASK = 0x01
LKA_SHADOW_MSB_BYTE = 5
LKA_SHADOW_LSB_BYTE = 6
LKA_SHADOW_CURVATURE_SCALE = 1e-6
NATIVE_CURVATURE_STEP = 0.00002
MAX_SHADOW_CURVATURE_CAN = int(((1 << 15) - 1) * LKA_SHADOW_CURVATURE_SCALE / NATIVE_CURVATURE_STEP)

HUMAN_TURN_ANGLE_DEG = 45.0
HUMAN_TURN_HOLD_S = 1.5
HUMAN_TURN_HOLD_PRETURNED_S = 3.0
_DEFAULT_STEER_DT = CarControllerParams.STEER_STEP * DT_CTRL

_F32_0_1 = np.float32(0.1)
_F32_1600 = np.float32(1600.0)
_F32_DEG2RAD = np.float32(math.pi / 180.0)
_F32_50000 = np.float32(50000.0)
_F32_1000 = np.float32(1000.0)


class StratosphereLateralResult(NamedTuple):
  apply_curvature: float
  curvature_rate: float
  path_offset: float
  path_angle: float
  ramp_type: int
  precision_type: int
  lateralUncertainty: float
  range_max: int = 0


class StratosphereHumanTurnDetector:
  """dt-aware manual-turn detector (works identically at 100 Hz CD6 and 20 Hz CAN-FD/C2)."""

  def __init__(self) -> None:
    self.hold_timer_s = 0.0
    self.active = False
    self._active_last = False
    self._pressed_last = False
    self._press_started_preturned = False

  def update(self, enabled: bool, steering_pressed: bool, steering_angle_deg: float, dt: float = _DEFAULT_STEER_DT) -> bool:
    self._active_last = self.active
    if steering_pressed and not self._pressed_last:
      self._press_started_preturned = abs(steering_angle_deg) > HUMAN_TURN_ANGLE_DEG
    self._pressed_last = steering_pressed
    if not enabled:
      self.hold_timer_s = 0.0
    elif steering_pressed and abs(steering_angle_deg) > HUMAN_TURN_ANGLE_DEG:
      self.hold_timer_s += float(dt)
    else:
      self.hold_timer_s = 0.0
    hold_req = HUMAN_TURN_HOLD_PRETURNED_S if self._press_started_preturned else HUMAN_TURN_HOLD_S
    self.active = self.hold_timer_s >= hold_req
    return self.active

  @property
  def just_released(self) -> bool:
    return self._active_last and not self.active

  def reset(self) -> None:
    self.hold_timer_s = 0.0
    self.active = False
    self._active_last = False
    self._pressed_last = False
    self._press_started_preturned = False


class StratosphereSharedState:
  def __init__(self) -> None:
    self.path_angle_last = 0.0
    self.precision_type = 1
    self.bp_curvature_deviation_limited = False
    self.human_turn_detector = StratosphereHumanTurnDetector()


def stratosphere_lat_ctl2_checksum(mode: int, counter: int, dat: bytes) -> int:
  curvature = (dat[2] << 3) | (dat[3] >> 5)
  curvature_rate = (dat[6] << 3) | (dat[7] >> 5)
  path_angle = ((dat[3] & 0x1F) << 6) | (dat[4] >> 2)
  path_offset = ((dat[4] & 0x3) << 8) | dat[5]
  checksum = mode + counter
  for sig_val in (curvature, curvature_rate, path_angle, path_offset):
    checksum += sig_val + (sig_val >> 8)
  return 0xFF - (checksum & 0xFF)


def create_stratosphere_lka_msg(packer, CAN: CanBus, angle_mode_engaged: bool, shadow_curvature: float):
  addr, dat, bus = packer.make_can_msg("Lane_Assist_Data1", CAN.main, {})
  buf = bytearray(dat)
  raw = int(round(shadow_curvature / LKA_SHADOW_CURVATURE_SCALE))
  raw = max(-32768, min(32767, raw)) & 0xFFFF
  buf[LKA_ANGLE_MODE_BYTE] |= LKA_ANGLE_MODE_MASK if angle_mode_engaged else 0
  buf[LKA_SHADOW_MSB_BYTE] = (raw >> 8) & 0xFF
  buf[LKA_SHADOW_LSB_BYTE] = raw & 0xFF
  return addr, bytes(buf), bus


def create_stratosphere_lat_ctl_msg(
  packer, CAN: CanBus, lat_active: bool, ramp_type: int, precision_type: int,
  path_offset: float, path_angle: float, curvature: float, curvature_rate: float, range_max: int = 0,
):
  values = {
    "LatCtlRng_L_Max": max(0, min(126, int(range_max))),
    "HandsOffCnfm_B_Rq": 0,
    "LatCtl_D_Rq": 1 if lat_active else 0,
    "LatCtlRampType_D_Rq": ramp_type,
    "LatCtlPrecision_D_Rq": precision_type,
    "LatCtlPathOffst_L_Actl": path_offset,
    "LatCtlPath_An_Actl": path_angle,
    "LatCtlCurv_NoRate_Actl": curvature_rate,
    "LatCtlCurv_No_Actl": curvature,
  }
  return packer.make_can_msg("LateralMotionControl", CAN.main, values)


def create_stratosphere_lat_ctl2_msg(
  packer, CAN: CanBus, mode: int, ramp_type: int, precision_type: int,
  path_offset: float, path_angle: float, curvature: float, curvature_rate: float, counter: int,
):
  values = {
    "LatCtl_D2_Rq": mode,
    "LatCtlRampType_D_Rq": ramp_type,
    "LatCtlPrecision_D_Rq": precision_type,
    "LatCtlPathOffst_L_Actl": path_offset,
    "LatCtlPath_An_Actl": path_angle,
    "LatCtlCurv_No_Actl": curvature,
    "LatCtlCrv_NoRate2_Actl": curvature_rate,
    "HandsOffCnfm_B_Rq": 0,
    "LatCtlPath_No_Cnt": counter,
    "LatCtlPath_No_Cs": 0,
  }
  dat = packer.make_can_msg("LateralMotionControl2", CAN.main, values)[1]
  values["LatCtlPath_No_Cs"] = stratosphere_lat_ctl2_checksum(mode, counter, dat)
  return packer.make_can_msg("LateralMotionControl2", CAN.main, values)


def quiet_cluster_display(address: int, data: bytes) -> bool:
  if len(data) != 8:
    return False
  if address == 0x18A:
    return ((data[5] >> 2) & 7) <= 1 and not (
      data[0] & 0xE0 or data[1] & 1 or data[3] & 0xF0 or data[4] & 0xC0 or data[5] & 0x80 or data[6] & 0x3F)
  if address == 0x3D8:
    return data[6] >> 3 in (0, 30) and not (data[4] & 0x0D or data[5] & 0x18 or data[6] & 6)
  return False


class StratosphereLateral:
  """Complete standalone Stratosphere lateral coordinator for Ford & Lincoln vehicles."""

  def __init__(self, CP, inputs, packer, CAN, *, native_pinion_model=None, native_pinion_slip: float = 0.0):
    from openpilot.starpilot.car.ford.stratosphere_controller import StratosphereController

    self.CP = CP
    self.inputs = inputs
    self.packer = packer
    self.CAN = CAN
    self.shared = StratosphereSharedState()
    self.cd6_100hz_latched = bool(CP.safetyConfigs and (int(CP.safetyConfigs[-1].safetyParam) & STRATOSPHERE_100HZ))
    self.controller = StratosphereController(CP, inputs, self.shared, cd6_100hz_latched=self.cd6_100hz_latched)
    self.frame = 0
    self.lateral_active = False
    self.frame_valid = False
    self.last_measured_curvature = 0.0
    self.lateral_uncertainty = 0.0
    self._bad_pinion_cs_count = 0
    self._pinion_cs_fault = False
    self.speed_history = deque(maxlen=6)
    self.measured_history = deque([0] * 6, maxlen=6)
    self.measured_speed = 0
    self.measured_seen = False
    self.native_pinion_model = native_pinion_model
    self.native_pinion_slip = np.float32(native_pinion_slip)
    self._native_pinion_l = np.float32(native_pinion_model.l) if native_pinion_model is not None else np.float32(1.0)
    self._native_pinion_sr = np.float32(native_pinion_model.sR) if native_pinion_model is not None else np.float32(1.0)

  @property
  def steer_step(self) -> int:
    return 1 if self.cd6_100hz_latched else CarControllerParams.STEER_STEP

  @property
  def autotuner(self):
    return self.controller.autotuner

  def observe_can(self, can_list) -> None:
    main_bus = self.CAN.main
    has_pinion = self.native_pinion_model is not None
    pinion_slip = self.native_pinion_slip
    pinion_l = float(self._native_pinion_l)
    pinion_sr = self._native_pinion_sr
    for _, batch in can_list:
      for address, data, bus in batch:
        if bus != main_bus or len(data) != 8:
          continue
        if address == 0x415 and data[2] >> 6 == 3:
          speed = np.float32(((data[0] << 8) | data[1]) * .01 * (1. / 3.6))
          self.measured_speed = math.floor(float(np.float32(speed * _F32_1000)) + .5)
          self.speed_history.append(self.measured_speed)
        elif address == 0x7E and has_pinion:
          raw_angle = ((data[2] & 0x7F) << 8) | data[3]
          angle = np.float32(np.float32(raw_angle) * _F32_0_1 - _F32_1600)
          radians = np.float32(angle * _F32_DEG2RAD)
          speed = np.float32(max(self.measured_speed * 0.001, .1))
          slip_speed = np.float32(pinion_slip * np.float32(speed * speed))
          factor = np.float32(1. / (1. - float(slip_speed)) / pinion_l)
          curvature = np.float32(np.float32(radians * factor) / pinion_sr)
          raw = float(np.float32(curvature * _F32_50000))
          self.measured_history.append(math.floor(raw + .5) if raw >= 0 else math.ceil(raw - .5))
          self.measured_seen = True
        elif address == 0x91 and (data[6] >> 4) & 3 == 3 and not self.inputs.bp_pinion_curvature_enabled:
          yaw = np.float32(((data[2] << 8) | data[3]) * .0002 - 6.5)
          speed = np.float32(self.measured_speed * 0.001)
          curvature = np.float32(yaw / max(speed, np.float32(.1)))
          raw = float(np.float32(curvature * _F32_50000))
          self.measured_history.append(math.floor(raw + .5) if raw >= 0 else math.ceil(raw - .5))
          self.measured_seen = True

  def _shadow_outside_native_range(self) -> bool:
    if not self.measured_seen or self.measured_speed <= 10_000:
      return False
    error = 150 if self.native_pinion_model is not None else round(CarControllerParams.CURVATURE_ERROR / NATIVE_CURVATURE_STEP)
    limit = MAX_SHADOW_CURVATURE_CAN + error + 1
    return min(self.measured_history) > limit or max(self.measured_history) < -limit

  def update_params(self, params, frame: int, *, frame_valid: bool) -> None:
    self.frame = frame
    self.frame_valid = frame_valid
    self.controller.update_angle_params(params)

  def step_lateral(self, CC, CS, actuators, apply_curvature_last):
    if (self.CP.carFingerprint == CAR.LINCOLN_AVIATOR_MK2 and
        self.inputs.bp_pinion_curvature_enabled and not bool(getattr(CS, "pinion_checksum_valid", True))):
      self._bad_pinion_cs_count = min(self._bad_pinion_cs_count + 1, 10)
    else:
      self._bad_pinion_cs_count = 0
    self._pinion_cs_fault = self._bad_pinion_cs_count >= 3
    if self._pinion_cs_fault:
      measured = -float(CS.out.yawRate) / max(float(CS.out.vEgoRaw), 0.1)
    else:
      measured = self.inputs.get_current_curvature(CS)
    self.last_measured_curvature = measured if math.isfinite(measured) else 0.0
    self.lateral_active = bool(CC.latActive)

    self.controller._pinion_cs_fault = self._pinion_cs_fault
    shadow_unavailable = bool(self.CP.flags & FordFlags.CANFD) and self._shadow_outside_native_range()
    if shadow_unavailable or not self.frame_valid or not self.controller.inputs_valid(CS, actuators):
      CC = structs.CarControl.new_message(latActive=False)

    self.controller.native_curvature_bounds = None
    if self.measured_seen and CS.out.vEgoRaw > 10.:
      if self.native_pinion_model is not None:
        error = 150 * 0.00002
        low = -max(self.measured_history) * 0.00002 - error
        high = -min(self.measured_history) * 0.00002 + error
      else:
        history = list(self.measured_history)
        sample_step = max((abs(b - a) for a, b in zip(history[:-1], history[1:], strict=True)), default=0)
        error = max(0.0, CarControllerParams.CURVATURE_ERROR - (sample_step + 1) * 0.00002)
        current_native = -self.measured_history[-1] * 0.00002
        low = current_native - error
        high = current_native + error
      low = max(low, measured - CarControllerParams.CURVATURE_ERROR)
      high = min(high, measured + CarControllerParams.CURVATURE_ERROR)
      if low <= high:
        self.controller.native_curvature_bounds = (low, high)

    lat = self.controller.update_angle_strategy(CC, CS, actuators)
    self.lateral_uncertainty = float(lat.lateralUncertainty)
    lat_active = CC.latActive and not (self.controller.angle_human_turn_active or self.controller.angle_stall_blip_active)

    can_sends = []
    if self.CP.flags & FordFlags.CANFD:
      mode = 1 if lat_active else 0
      counter = (self.frame // CarControllerParams.STEER_STEP) % 0x10
      can_sends.append(create_stratosphere_lat_ctl2_msg(
        self.packer, self.CAN, mode, lat.ramp_type, lat.precision_type,
        -lat.path_offset, -lat.path_angle, -lat.apply_curvature, -lat.curvature_rate, counter,
      ))
    else:
      can_sends.append(create_stratosphere_lat_ctl_msg(
        self.packer, self.CAN, lat_active, lat.ramp_type, lat.precision_type,
        -lat.path_offset, -lat.path_angle, -lat.apply_curvature, -lat.curvature_rate,
        range_max=lat.range_max,
      ))
    return can_sends, float(lat.apply_curvature)

  def step_lka(self, _CC, _hud_control):
    return create_stratosphere_lka_msg(self.packer, self.CAN, True, -self.controller.bp_kappa_cmd)

  def order_can_sends(self, frames):
    if not self.CP.flags & (FordFlags.CANFD | FordFlags.NEW_PORT) and qualified_aol(self.CP, marked_only=True) and not self.lateral_active:
      frames = [(a, d, b) for a, d, b in frames if b != self.CAN.main or not quiet_cluster_display(a, d)]
    if self.frame % self.steer_step or self.frame % CarControllerParams.LKA_STEP:
      return frames
    lka, lmc = [], []
    steering_address = 0x3D6 if self.CP.flags & FordFlags.CANFD else 0x3D3
    for index, (address, data, bus) in enumerate(frames):
      if bus == self.CAN.main and len(data) == 8:
        if address == 0x3CA:
          lka.append(index)
        elif address == steering_address:
          lmc.append(index)
    if len(lka) != 1 or len(lmc) != 1 or lka[0] < lmc[0]:
      return frames
    reordered = list(frames)
    reordered.insert(lmc[0], reordered.pop(lka[0]))
    return reordered
