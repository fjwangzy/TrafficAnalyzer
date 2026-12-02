"""Telemetry-only mode policy; never supplies geographic coordinates to association."""

from dataclasses import asdict, replace
import math
from utils_local.flight_motion import FlightMotionClassifier


def make_classifier(config):
    motion = config.get("flight_motion", {})
    return FlightMotionClassifier(
        hover_speed_mps=motion.get(
            "hover_enter_speed_mps", motion.get("hover_speed_mps", 1.0)
        ),
        hover_confirm_sec=motion.get("hover_confirm_sec", 15.0),
        cruise_max_speed_mps=motion.get(
            "max_cruise_speed_mps", motion.get("cruise_max_speed_mps", 12.0)
        ),
        max_nadir_deviation_deg=motion.get("max_nadir_deviation_deg", 10.0),
        max_roll_deg=motion.get("max_roll_deg", 5.0),
        allow_roll_with_visual_validation=motion.get(
            "allow_roll_with_visual_validation", False
        ),
        max_roll_visual_validation_deg=motion.get(
            "max_roll_visual_validation_deg", 15.0
        ),
        max_vertical_speed_mps=motion.get("max_vertical_speed_mps", 2.0),
        max_yaw_rate_dps=motion.get("max_yaw_rate_dps", 15.0),
        max_zoom_drift_ratio=motion.get("max_zoom_drift_ratio", 0.02),
        speed_consistency_mps=motion.get("speed_consistency_mps", 3.0),
        speed_inconsistency_confirm_sec=motion.get(
            "speed_inconsistency_confirm_sec", 1.0
        ),
        hover_exit_speed_mps=motion.get("hover_exit_speed_mps", 1.5),
        hover_max_radius_p95_m=motion.get("hover_max_radius_p95_m", 5.0),
        hover_exit_radius_m=motion.get("hover_exit_radius_m", 8.0),
        hover_exit_confirm_sec=motion.get("hover_exit_confirm_sec", 2.0),
    )


class FlightModePolicy:
    def __init__(self, config):
        cfg = config.get("flight_motion", {})
        self.policy = cfg.get("compensation_policy", "always_visual")
        if self.policy not in {"always_visual", "auto_hover_off"}:
            raise ValueError("unknown flight compensation policy")
        self.classifier = make_classifier(config)
        self.stale_sec = float(cfg.get("telemetry_stale_sec", 0.5))
        if not math.isfinite(self.stale_sec) or self.stale_sec <= 0:
            raise ValueError("telemetry_stale_sec must be positive")
        self.last_telemetry_time = None
        self.last_change_source = None
        self.last_pose = None
        self.last_source = None
        self.suspend_until = float("-inf")

    def apply(self, frame):
        telemetry = frame.telemetry or {}
        now = float(frame.timestamp)
        stamp = telemetry.get("timestamp")
        pose = tuple(
            telemetry.get(k)
            for k in ("gimbal_yaw", "gimbal_pitch", "gimbal_roll", "zoom_factor")
        )
        if stamp != self.last_telemetry_time:
            self.last_change_source = now
        stale = (
            stamp is None
            or self.last_change_source is None
            or now - self.last_change_source > self.stale_sec
        )
        reversal = self.last_source is not None and now <= self.last_source
        pose_changed = self.last_pose is not None and pose != self.last_pose
        if self.policy == "auto_hover_off" and pose_changed:
            self.suspend_until = now + self.classifier.hover_confirm_sec
        phase = self.classifier.observe(frame.telemetry)
        disabled = (
            self.policy == "auto_hover_off"
            and phase.phase == "hover_verified"
            and phase.formal_pose_eligible
            and not phase.reasons
            and not stale
            and not reversal
            and not pose_changed
            and now >= self.suspend_until
        )
        if self.policy == "auto_hover_off" and (stale or reversal):
            phase = replace(
                phase,
                phase="telemetry_unavailable",
                formal_pose_eligible=False,
                reasons=(
                    *phase.reasons,
                    "telemetry_stale" if stale else "source_time_reversal",
                ),
            )
            self.classifier = make_classifier_from_existing(self.classifier)
        frame.flight_phase_snapshot = asdict(phase)
        frame.motion_policy = {
            "policy": self.policy,
            "compensation_disabled": disabled,
            "mode": "hover" if disabled else "visual",
            "quality_basis": "telemetry_pose" if disabled else "visual_pose",
        }
        self.last_telemetry_time, self.last_pose, self.last_source = stamp, pose, now


def make_classifier_from_existing(classifier):
    # Reset observations without silently changing configured thresholds.
    import inspect

    return FlightMotionClassifier(
        **{
            name: getattr(classifier, name)
            for name in inspect.signature(FlightMotionClassifier).parameters
        }
    )
