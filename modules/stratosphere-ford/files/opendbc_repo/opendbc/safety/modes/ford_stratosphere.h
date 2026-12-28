/**
 * Stratosphere standalone 100 Hz CD6 Ford safety checks (bit 15 opt-in).
 *
 * Included by opendbc/safety/modes/ford.h right after bluepilot_lateral/safety/ford.h.
 * When bit 15 (FORD_STRATOSPHERE_100HZ_MASK) is clear, ford_stratosphere_100hz stays false
 * and stock StarPilot / BluePilot Ford safety runs unmodified.
 */

#pragma once

#define FORD_STRATOSPHERE_C3_MAX_CAN 1600
#define FORD_STRATOSPHERE_C3_ROC_100HZ 40

static bool ford_stratosphere_100hz = false;
static int ford_stratosphere_path_angle_last = 0;
static int ford_stratosphere_path_offset_last = 0;
static int ford_stratosphere_curv_rate_last = 0;

static inline void ford_stratosphere_init(uint16_t configured_param, bool lka_steering, bool canfd) {
  ford_stratosphere_100hz = !lka_steering && !canfd && ford_bp_lateral &&
                            ((configured_param & FORD_STRATOSPHERE_100HZ_MASK) != 0U);
  ford_stratosphere_path_angle_last = 0;
  ford_stratosphere_path_offset_last = 0;
  ford_stratosphere_curv_rate_last = 0;
}

static inline bool ford_stratosphere_path_angle_checks(int desired_path_angle, bool steer_control_enabled,
                                                       const AngleSteeringLimits limits) {
  bool violation = false;
  if (steer_control_enabled) {
    float speed = ((float)vehicle_speed.min / VEHICLE_SPEED_FACTOR) - 1.0f;
    int delta_roc = (int)(safety_interpolate(limits.angle_rate_up_lookup, speed) * limits.angle_deg_to_can) + 1;
    int highest = ford_stratosphere_path_angle_last + delta_roc;
    int lowest = ford_stratosphere_path_angle_last - delta_roc;
    violation |= safety_max_limit_check(desired_path_angle, highest, lowest);
  } else {
    violation |= (desired_path_angle != 0);
  }
  return violation;
}

static inline bool ford_stratosphere_path_offset_checks(int desired_path_offset, bool steer_control_enabled,
                                                        const AngleSteeringLimits limits) {
  bool violation = false;
  if (steer_control_enabled) {
    float speed = ((float)vehicle_speed.min / VEHICLE_SPEED_FACTOR) - 1.0f;
    int delta_roc = (int)(safety_interpolate(limits.angle_rate_up_lookup, speed) * limits.angle_deg_to_can) + 1;
    int highest = ford_stratosphere_path_offset_last + delta_roc;
    int lowest = ford_stratosphere_path_offset_last - delta_roc;
    violation |= safety_max_limit_check(desired_path_offset, highest, lowest);
  } else {
    violation |= (desired_path_offset != 0);
  }
  return violation;
}

static inline bool ford_stratosphere_c3_checks(int desired_curvature_rate, bool steer_control_enabled) {
  bool violation = false;
  if (steer_control_enabled) {
    violation |= safety_max_limit_check(desired_curvature_rate, FORD_STRATOSPHERE_C3_MAX_CAN, -FORD_STRATOSPHERE_C3_MAX_CAN);
    int highest = ford_stratosphere_curv_rate_last + FORD_STRATOSPHERE_C3_ROC_100HZ;
    int lowest = ford_stratosphere_curv_rate_last - FORD_STRATOSPHERE_C3_ROC_100HZ;
    violation |= safety_max_limit_check(desired_curvature_rate, highest, lowest);
  } else {
    violation |= (desired_curvature_rate != 0);
  }
  return violation;
}

#define FORD_STRATOSPHERE_LIMITS_100HZ(max_curv_err) {                                           \
  .base = {                                                                                      \
    .max_curvature = 1000,                                                                       \
    .curvature_to_can = 50000,                                                                   \
    .frequency = 100U,                                                                           \
    .max_curvature_error = (max_curv_err),                                                       \
    .curvature_error_min_speed = 10.0f,                                                          \
  },                                                                                             \
  .curvature_rate_up_lookup = {                                                                  \
    {5.0f, 16.0f, 25.0f},                                                                        \
    {0.0005f, 0.00028f, 0.000036f}                                                               \
  },                                                                                             \
  .curvature_rate_down_lookup = {                                                                \
    {5.0f, 16.0f, 25.0f},                                                                        \
    {0.000505f, 0.0002828f, 0.00003636f}                                                         \
  },                                                                                             \
  .limit_lateral_acceleration = false,                                                           \
}

static inline bool ford_stratosphere_lmc_tx(unsigned int raw_curvature, unsigned int raw_curvature_rate,
                                            unsigned int raw_path_offset, unsigned int raw_path_angle,
                                            bool steer_control_enabled) {
  static const FordBpCurvatureLimits STRATOSPHERE_CURV_100HZ = FORD_STRATOSPHERE_LIMITS_100HZ(100);
  static const FordBpCurvatureLimits STRATOSPHERE_CURV_100HZ_PINION = FORD_STRATOSPHERE_LIMITS_100HZ(150);

  // Exact 1/5 per-tick mirror of 20 Hz path_angle & path_offset bounds (identical physical rad/s & m/s)
  static const AngleSteeringLimits STRATOSPHERE_PATH_ANGLE_100HZ = {
    .max_angle = 1000,
    .angle_deg_to_can = 2000,
    .angle_rate_up_lookup = {
      .x = {10.0f, 15.0f, 25.0f},
      .y = {0.01122f, 0.00867f, 0.001836f}
    },
    .angle_rate_down_lookup = {
      .x = {10.0f, 15.0f, 25.0f},
      .y = {0.01122f, 0.00867f, 0.001836f}
    },
    .frequency = 100U,
  };

  static const AngleSteeringLimits STRATOSPHERE_PATH_OFFSET_100HZ = {
    .max_angle = 100,
    .angle_deg_to_can = 100,
    .angle_rate_up_lookup = {
      .x = {5.0f, 15.0f, 25.0f},
      .y = {0.01f, 0.005f, 0.002f}
    },
    .angle_rate_down_lookup = {
      .x = {5.0f, 15.0f, 25.0f},
      .y = {0.01f, 0.005f, 0.002f}
    },
    .frequency = 100U,
  };

  const FordBpCurvatureLimits *limits = ford_bp_pinion_curvature ? &STRATOSPHERE_CURV_100HZ_PINION : &STRATOSPHERE_CURV_100HZ;
  const BP_HOST_CURVATURE_LIMITS *base = &limits->base;

  int desired_curvature = (int)raw_curvature - (int)FORD_INACTIVE_CURVATURE;
  int desired_curvature_rate = (int)raw_curvature_rate - (int)FORD_INACTIVE_CURVATURE_RATE;
  int desired_path_offset = (int)raw_path_offset - (int)FORD_INACTIVE_PATH_OFFSET;
  int desired_path_angle = (int)raw_path_angle - (int)FORD_INACTIVE_PATH_ANGLE;

  bool violation = false;

  int curvature_min_can = (int)(FORD_CURVATURE_MIN * base->curvature_to_can);
  int curvature_max_can = (int)(FORD_CURVATURE_MAX * base->curvature_to_can);
  violation |= (desired_curvature < curvature_min_can) || (desired_curvature > curvature_max_can);

  int next_c3 = 0;
  if (ford_bp_angle_mode_engaged && (desired_curvature == 0)) {
    violation |= ford_stratosphere_c3_checks(desired_curvature_rate, steer_control_enabled);
    next_c3 = desired_curvature_rate;
  } else {
    violation |= (desired_curvature_rate != 0);
  }

  int path_offset_min_can = (int)(FORD_PATH_OFFSET_MIN * STRATOSPHERE_PATH_OFFSET_100HZ.angle_deg_to_can);
  int path_offset_max_can = (int)(FORD_PATH_OFFSET_MAX * STRATOSPHERE_PATH_OFFSET_100HZ.angle_deg_to_can);
  violation |= (desired_path_offset < path_offset_min_can) || (desired_path_offset > path_offset_max_can);

  float path_angle_min_phys = ford_bp_angle_mode_engaged ? FORD_DBC_PATH_ANGLE_MIN : FORD_PATH_ANGLE_MIN;
  float path_angle_max_phys = ford_bp_angle_mode_engaged ? FORD_DBC_PATH_ANGLE_MAX : FORD_PATH_ANGLE_MAX;
  int path_angle_min_can = (int)(path_angle_min_phys * STRATOSPHERE_PATH_ANGLE_100HZ.angle_deg_to_can);
  int path_angle_max_can = (int)(path_angle_max_phys * STRATOSPHERE_PATH_ANGLE_100HZ.angle_deg_to_can);
  violation |= (desired_path_angle < path_angle_min_can) || (desired_path_angle > path_angle_max_can);

  violation |= ford_bp_curvature_cmd_checks(desired_curvature, steer_control_enabled, limits);

  if ((desired_curvature == 0) && ford_bp_angle_mode_engaged) {
    int shadow_curvature_can = (int)((float)ford_bp_shadow_curvature_raw * FORD_BP_LKA_SHADOW_RAW_TO_CAN);
    violation |= ford_shadow_curvature_error_check(shadow_curvature_can, steer_control_enabled, *base);
  }

  violation |= ford_stratosphere_path_angle_checks(desired_path_angle, steer_control_enabled, STRATOSPHERE_PATH_ANGLE_100HZ);
  violation |= ford_stratosphere_path_offset_checks(desired_path_offset, steer_control_enabled, STRATOSPHERE_PATH_OFFSET_100HZ);

  // Commit baselines strictly after the entire frame passes all checks so a rejected frame
  // can never advance the slew window.
  if (!violation) {
    ford_stratosphere_path_angle_last = desired_path_angle;
    ford_stratosphere_path_offset_last = desired_path_offset;
    ford_stratosphere_curv_rate_last = next_c3;
  }

  return violation;
}
