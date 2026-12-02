import numpy as np

from elements.FrameElement import FrameElement
from elements.TrackElement import TrackElement
from nodes.LaneChangeDetectionNode import LaneChangeDetectionNode


def _frame(track: TrackElement, timestamp: float = 11.0) -> FrameElement:
    frame = FrameElement("test", np.zeros((32, 32, 3)), timestamp, timestamp * 10, {})
    frame.active_tracks = {track.id: track}
    frame.mature_tracks = {track.id: track}
    return frame


def test_detects_one_trajectory_only_lane_change_without_lane_geometry():
    track = TrackElement(7, 0.0)
    track.trajectory_output_eligible = True
    track.position_history_enu_m = [
        (0.0, 0.0, 0.0), (1.0, 0.0, 1.0), (2.0, 0.0, 2.0), (3.0, 0.0, 3.0),
        (4.0, 0.0, 4.0), (5.0, 1.0, 5.0), (6.0, 2.0, 6.0), (7.0, 3.0, 7.0),
        (8.0, 4.0, 8.0), (9.0, 4.0, 9.0), (10.0, 4.0, 10.0), (11.0, 4.0, 11.0),
    ]
    node = LaneChangeDetectionNode({"lane_change_detection": {"min_lateral_displacement_m": 2.0}})

    result = node.process(_frame(track))

    assert result.lane_change_events[0]["track_id"] == 7
    assert result.lane_change_events[0]["direction"] == "left"
    assert result.lane_change_events[0]["inference_basis"] == "trajectory_only_enu"
    assert result.lane_change_events[0]["from_lane"] == "TL-ENU-0001"
    assert result.lane_change_events[0]["to_lane"] == "TL-ENU-0002"
    assert result.lane_change_events[0]["lane_source"] == "trajectory_inference"
    assert node.process(_frame(track)).lane_change_events == []


def test_does_not_call_a_normal_turn_a_lane_change():
    track = TrackElement(8, 0.0)
    track.trajectory_output_eligible = True
    track.position_history_enu_m = [
        (0.0, 0.0, 0.0), (1.0, 0.0, 1.0), (2.0, 0.0, 2.0), (3.0, 0.0, 3.0),
        (4.0, 0.0, 4.0), (5.0, 0.5, 5.0), (6.0, 1.5, 6.0), (6.5, 2.5, 7.0),
        (6.5, 3.5, 8.0), (6.5, 4.5, 9.0), (6.5, 5.5, 10.0), (6.5, 6.5, 11.0),
    ]

    result = LaneChangeDetectionNode({"lane_change_detection": {"min_lateral_displacement_m": 2.0}}).process(_frame(track))

    assert result.lane_change_events == []


def test_lane_change_is_rotation_and_travel_direction_invariant():
    from utils_local.lane_change import detect_lane_change
    import math
    for angle in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
        for side in (-1, 1):
            rows = []
            for t in range(12):
                x, y = float(t), side * min(4, max(0, t - 4))
                rows.append((x * math.cos(angle) - y * math.sin(angle),
                             x * math.sin(angle) + y * math.cos(angle), float(t)))
            fact = detect_lane_change(rows, min_lateral_displacement=2)
            assert fact is not None
            assert fact['direction'] == ('left' if side > 0 else 'right')
