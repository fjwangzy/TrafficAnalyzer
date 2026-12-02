import json
from unittest.mock import patch

import numpy as np
import pytest

from elements.FrameElement import FrameElement
from elements.TrackElement import TrackElement
from nodes.ImageMotionEstimationNode import ImageMotionEstimationNode
from nodes.FlightGeoReferenceNode import FlightGeoReferenceNode
from nodes.SpeedEstimationNode import SpeedEstimationNode
from nodes.ConflictDetectionNode import ConflictDetectionNode
from nodes.TrackerInfoUpdateNode import TrackerInfoUpdateNode
from services.MissionTrajectoryArchive import (
    MissionTrajectoryArchive,
    _derive_maneuvers,
)
from utils_local.analytics_schedule import AnalyticsScheduler


def frame(t, telemetry=True):
    f = FrameElement(
        "fixture", np.zeros((80, 120, 3), np.uint8), t, round(t * 10) + 1, {}
    )
    f.id_list = [1]
    f.geo_analytics_eligible = f.tcc_analytics_eligible = True
    if telemetry:
        f.telemetry = {
            "timestamp": t,
            "position_gcj02": {"longitude": 117.0, "latitude": 36.0},
            "horizontal_speed": 0.0,
            "gimbal_pitch": -90.0,
            "gimbal_roll": 0.0,
            "gimbal_yaw": 0.0,
            "zoom_factor": 1.0,
            "altitude_agl": 100.0,
        }
    return f


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "3"])
def test_invalid_interval(value):
    with pytest.raises(ValueError):
        AnalyticsScheduler({"analytics_schedule": {"speed_interval_frames": value}})


def test_schedule_prerequisites_and_boundaries():
    scheduler = AnalyticsScheduler(
        {
            "analytics_schedule": {
                "state_interval_frames": 5,
                "speed_interval_frames": 5,
                "conflict_interval_frames": 3,
            }
        }
    )
    rows = []
    for i in range(7):
        f = frame(i * 0.1)
        scheduler.apply(f)
        rows.append(f.analytics_schedule["run"])
    assert rows[0] == rows[3] == rows[6] == dict(state=True, speed=True, conflict=True)
    assert rows[1] == dict(state=False, speed=False, conflict=False)
    f = frame(0.8)
    f.id_list = [1, 2]
    scheduler.apply(f)
    assert f.analytics_schedule["refresh_ids"] == [2]
    assert not f.analytics_schedule["run"]["conflict"]


def test_skip_never_reemits_conflict():
    f = frame(0.1)
    f.analytics_schedule = {"run": {"conflict": False}}
    f.conflict_events = [{"old": True}]
    ConflictDetectionNode({}).process(f)
    assert f.conflict_events == []
    assert f.tcc_diagnostics["status"] == "skipped_by_schedule"


def test_speed_hold_and_immediate_quality_invalidation():
    f = frame(0.3)
    track = TrackElement(1, 0.0)
    track.trajectory_output_eligible = True
    track.position_history_enu_m = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.1), (2.0, 0.0, 0.2)]
    f.active_tracks = f.buffer_tracks = f.mature_tracks = {1: track}
    node = SpeedEstimationNode({})
    node.process(f)
    assert track.speed_computed_at == 0.3
    speed = track.avg_speed_kmh
    f.analytics_schedule = {"run": {"speed": False}}
    f.timestamp = 0.4
    node.process(f)
    assert track.avg_speed_kmh == speed and track.speed_computed_at == 0.3
    f.geo_analytics_eligible = False
    node.process(f)
    assert track.avg_speed_kmh is None and track.speed_computed_at is None


def test_raw_class_votes_recorded_when_derivation_skipped():
    node = TrackerInfoUpdateNode({})
    track = TrackElement(1, 0.0)
    node._state_timestamp = 0.0
    node._update_live_vehicle_class(track, 3, "car", "fixture")
    node._derive_state = False
    node._update_live_vehicle_class(track, 0, "pedestrian", "fixture")
    assert len(track.class_id_history) == 2
    assert track.current_vehicle_class == "non_motor"
    assert track.vehicle_class == "motor"


def test_hover_skips_flow_and_recovery_uses_adjacent_reference():
    cfg = {
        "flight_motion": {
            "compensation_policy": "auto_hover_off",
            "hover_confirm_sec": 0.2,
        }
    }
    node = ImageMotionEstimationNode(cfg)
    with patch.object(
        node._estimator, "observe", wraps=node._estimator.observe
    ) as observe:
        for t in [0.0, 0.1, 0.2, 0.3]:
            f = frame(t)
            node.process(f)
        assert f.motion_policy["compensation_disabled"]
        count = observe.call_count
        assert node._estimator._previous_timestamp == 0.3
        f = frame(0.4)
        f.telemetry["gimbal_yaw"] = 1.0
        node.process(f)
        assert not f.motion_policy["compensation_disabled"]
        assert observe.call_count == count + 1
        assert node._estimator._previous_timestamp == 0.4
        f = frame(0.5)
        f.telemetry["gimbal_yaw"] = 1.0
        node.process(f)
        assert not f.motion_policy["compensation_disabled"]


def test_stale_telemetry_never_authorizes_hover():
    node = ImageMotionEstimationNode(
        {
            "flight_motion": {
                "compensation_policy": "auto_hover_off",
                "hover_confirm_sec": 0.2,
            }
        }
    )
    for t in [0.0, 0.1, 0.2, 0.3]:
        f = frame(t)
        node.process(f)
    f = frame(1.0)
    f.telemetry["timestamp"] = 0.3
    node.process(f)
    assert not f.motion_policy["compensation_disabled"]
    assert not f.flight_phase_snapshot["formal_pose_eligible"]


def test_hover_pose_quality_requires_valid_current_projection():
    cfg = {
        "flight_motion": {
            "compensation_policy": "auto_hover_off",
            "hover_confirm_sec": 0.2,
        }
    }
    motion, geo = ImageMotionEstimationNode(cfg), FlightGeoReferenceNode(cfg)
    for t in [0.0, 0.1, 0.2, 0.3]:
        f = frame(t)
        motion.process(f)
    with patch.object(geo, "_absolute_projection", return_value=(np.eye(3), True)):
        geo.process(f)
    assert f.geo_analytics_eligible
    assert f.geo_reference_quality["quality_basis"] == "telemetry_pose"
    assert f.visual_motion_quality["status"] != "verified"
    with patch.object(geo, "_absolute_projection", return_value=(None, False)):
        geo.process(f)
    assert not f.tcc_analytics_eligible


def test_hover_off_retains_real_anchor_and_absolute_projection():
    from nodes.MotionCompensationNode import MotionCompensationNode

    cfg = {
        "flight_motion": {
            "compensation_policy": "auto_hover_off",
            "hover_confirm_sec": 0.2,
        },
        "motion_compensation": {"anchor_gcj02": [117.0, 36.0]},
    }
    image, motion, geo = (
        ImageMotionEstimationNode(cfg),
        MotionCompensationNode(cfg),
        FlightGeoReferenceNode(cfg),
    )
    for t in [0.0, 0.1, 0.2, 0.3]:
        f = frame(t)
        f.calibration_mode = "telemetry"
        f.homography_matrix = np.eye(3)
        image.process(f)
        motion.process(f)
        geo.process(f)
    assert f.motion_policy["compensation_disabled"]
    assert f.geo_analytics_eligible and f.anchor_gcj02 is not None
    np.testing.assert_allclose(f.pixel_to_world_enu, np.eye(3), atol=1e-6)


def test_visual_recovery_estimates_adjacent_frame_translation():
    import cv2
    from test.test_image_motion_estimator import _textured_frame

    cfg = {
        "flight_motion": {
            "compensation_policy": "auto_hover_off",
            "hover_confirm_sec": 0.2,
        },
        "geo_reference": {"visual_max_width": 320},
    }
    node = ImageMotionEstimationNode(cfg)
    image = _textured_frame()
    for t in [0.0, 0.1, 0.2, 0.3]:
        f = frame(t)
        f.frame = image.copy()
        node.process(f)
    assert f.motion_policy["compensation_disabled"]
    transform = np.array([[1.0, 0.0, 8.0], [0.0, 1.0, 3.0], [0.0, 0.0, 1.0]])
    f = frame(0.4)
    f.telemetry["gimbal_yaw"] = 1.0
    f.frame = cv2.warpPerspective(image, transform, (320, 240))
    node.process(f)
    assert f.visual_motion_quality["status"] == "verified"
    np.testing.assert_allclose(f.camera_motion_warp, transform, atol=0.75)


def test_archive_freezes_lane_switch_and_preserves_old_missions(tmp_path):
    archive = MissionTrajectoryArchive(tmp_path, lane_change_enabled=False)
    archive.begin_mission(
        mission_id="new", source_profile_id="src", intersection_id="int"
    )
    assert archive.lane_model("new") is None
    recovered = MissionTrajectoryArchive(tmp_path, lane_change_enabled=True)
    assert not recovered.lane_change_for("new")
    old = tmp_path / "old"
    old.mkdir()
    (old / "manifest.json").write_text(json.dumps({"mission_id": "old"}))
    assert archive.lane_change_for("old")
    with patch(
        "utils_local.lane_change.detect_lane_change",
        side_effect=AssertionError("must skip"),
    ):
        assert _derive_maneuvers([], lane_change_enabled=False) == []


@pytest.mark.parametrize("interval", [2, 3, 5])
def test_short_conflict_rejects_unsampled_profile(interval):
    """A passing test demonstrates why this cadence cannot pass release gating."""
    from test.test_tcc_diagnostics import _config, _frame, _high_angle_xqh_pair

    scheduler = AnalyticsScheduler(
        {"analytics_schedule": {"conflict_interval_frames": interval}}
    )
    motor, other = _high_angle_xqh_pair()
    first = _frame(motor, other)
    scheduler.apply(first)
    motor, other = _high_angle_xqh_pair()
    baseline = _frame(motor, other)
    ConflictDetectionNode(_config()).process(baseline)
    assert baseline.conflict_events
    motor, other = _high_angle_xqh_pair()
    skipped = _frame(motor, other)
    skipped.timestamp += 0.1
    scheduler.apply(skipped)
    ConflictDetectionNode(_config()).process(skipped)
    assert skipped.tcc_diagnostics["status"] == "skipped_by_schedule"
    assert skipped.conflict_events == []


def test_resume_restores_all_frozen_analysis_settings(tmp_path, monkeypatch):
    from utils_local.analytics_schedule import restore_task_analysis_config

    archive = MissionTrajectoryArchive(
        tmp_path,
        lane_change_enabled=False,
        analysis_config={
            "compensation_policy": "auto_hover_off",
            "analytics_schedule": {"speed_interval_frames": 3},
        },
    )
    archive.begin_mission(
        mission_id="restore", source_profile_id="src", intersection_id="int"
    )
    monkeypatch.setenv("TRAJECTORY_STORAGE_PROFILE", "replay_v2")
    monkeypatch.setenv("TRAJECTORY_ARCHIVE_SPOOL_DIR", str(tmp_path))
    monkeypatch.setenv("MISSION_ID", "restore")
    cfg = {
        "lane_change_detection": {"enabled": True},
        "flight_motion": {},
        "analytics_schedule": {},
    }
    restore_task_analysis_config(cfg)
    assert cfg["lane_change_detection"]["enabled"] is False
    assert cfg["flight_motion"]["compensation_policy"] == "auto_hover_off"
    assert cfg["analytics_schedule"]["speed_interval_frames"] == 3
    assert cfg["analytics_schedule"]["conflict_interval_frames"] == 1


@pytest.mark.parametrize("manifest,workers,sampling", [
    ({}, False, False),
    ({"sampling_policy": {"enabled": False}}, True, False),
    ({"analysis_features": {"egress_enabled": False}, "sampling_policy": {"enabled": True}}, False, True),
    ({"analysis_features": {"egress_enabled": True}, "sampling_policy": {"enabled": True}}, True, True),
])
def test_local_resume_honors_archived_topology_and_sampling(tmp_path, monkeypatch, manifest, workers, sampling):
    from utils_local.analytics_schedule import restore_task_analysis_config

    mission = tmp_path / "resume"
    mission.mkdir()
    (mission / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setenv("TRAJECTORY_STORAGE_PROFILE", "replay_v2")
    monkeypatch.setenv("MISSION_ID", mission.name)
    monkeypatch.setenv("TRAJECTORY_ARCHIVE_SPOOL_DIR", str(tmp_path))
    cfg = {"pipeline": {"egress_enabled": True}, "history_sampling": {"enabled": True},
           "lane_change_detection": {}, "flight_motion": {}, "analytics_schedule": {}}
    restore_task_analysis_config(cfg, restore_local_topology=True)
    assert cfg["pipeline"]["egress_enabled"] is workers
    assert cfg["history_sampling"]["enabled"] is sampling


def test_archive_disabled_lane_change_keeps_full_speed_summary():
    from services.MissionTrajectoryArchive import _journey_from_segment
    from utils_local.trajectory_sampling import compact_journey

    points = [[float(t), float(min(4, max(0, t - 4)))] for t in range(12)]
    segment = {
        "track_id": 1,
        "termination_reason": "association_timeout",
        "trajectory_px": points,
        "trajectory_enu_m": points,
        "trajectory_gcj02": [None] * 12,
        "trajectory_frame_nums": list(range(12)),
        "trajectory_timestamps_sec": list(map(float, range(12))),
        "point_quality_lineage": [{"tracking_quality": "verified"}] * 12,
    }
    enabled = _journey_from_segment(segment, 0.0, True)
    disabled = _journey_from_segment(segment, 0.0, True, lane_change_enabled=False)
    assert any(m["kind"] == "lane_change" for m in enabled["maneuvers"])
    assert not any(m["kind"] == "lane_change" for m in disabled["maneuvers"])
    for journey in (enabled, disabled):
        compact_journey(
            journey, time_basis="2026-12-01T00:00:00+00:00", policy={"enabled": True}
        )
    assert (
        enabled["sampling"]["full_sequence_summary"]
        == disabled["sampling"]["full_sequence_summary"]
    )
    assert disabled["sampling"]["lane_change_detection_enabled"] is False
