from types import SimpleNamespace

from services.MissionTrajectoryArchive import _derive_maneuvers
from utils_local.model_outputs import enforcement_spatial_output, lane_transition


def test_lane_boundaries_use_verified_observations_without_bridging_missing_quality():
    fact = {'direction': 'left', 'start_time_sec': 5, 'end_time_sec': 11}
    rows = [{'timestamp': 4, 'lane_id': 'L1', 'quality': 'verified'},
            {'timestamp': 11, 'lane_id': 'L2', 'quality': 'verified'}]
    assert lane_transition(fact, rows)['from_lane'] == 'L1'
    assert lane_transition(fact, rows)['to_lane'] == 'L2'
    rows.insert(1, {'timestamp': 5, 'lane_id': None, 'quality': 'missing'})
    result = lane_transition(fact, rows)
    assert result['from_lane'] is None and result['to_lane'] == 'L2'
    assert result['lane_match_quality'] == 'unavailable'


def test_archive_maneuver_freezes_direction_and_lane_endpoints():
    points = [{'enu_m': [float(t), float(min(4, max(0, t - 4)))],
               'source_timestamp_sec': float(t), 'offset_ms': t * 1000,
               'quality': {'matched_lane_key': 'L1' if t < 7 else 'L2', 'road_match_quality': 'verified'}}
              for t in range(12)]
    from utils_local.trajectory_lanes import TrajectoryLaneModel
    event = next(b for b in _derive_maneuvers(points, TrajectoryLaneModel({'enabled': False})) if b['kind'] == 'lane_change')
    assert event['evidence']['direction'] == 'left'
    assert event['evidence']['from_lane'] == 'L1'
    assert event['evidence']['to_lane'] == 'L2'


def test_enforcement_coordinates_are_bounded_aligned_and_preserve_gaps():
    coords = [[117 + i / 100000, 36.7] for i in range(200)]
    coords[-2] = None
    track = SimpleNamespace(trajectory_gcj02=coords, trajectory_timestamps_sec=list(range(200)))
    result = enforcement_spatial_output(track, 199, '小清河北路')
    assert result['position']['coordinates'] == coords[-1]
    assert result['position']['location_name'] == '小清河北路'
    assert result['trajectory']['truncated']
    assert len(result['trajectory']['points']) == 128
    assert result['trajectory']['points'][0]['source_timestamp_sec'] == 72
    assert result['trajectory']['points'][-2]['coordinates'] is None


def test_enforcement_enu_is_explicit_and_missing_position_remains_null():
    result = enforcement_spatial_output(SimpleNamespace(current_position_enu_m=[2, 3]), 4)
    assert result['position']['coordinate_system'] == 'ENU'
    assert enforcement_spatial_output(SimpleNamespace(), 0) == {'position': None, 'trajectory': None}


def test_post_match_decoration_includes_this_frame_and_rounded_time():
    from utils_local.model_outputs import complete_lane_change_outputs
    event = {'track_id': 1, 'direction': 'right', 'start_time_sec': 5.0, 'end_time_sec': 11.367}
    track = SimpleNamespace(lane_history=[('L1', 5.0), ('L2', 11.366667)])
    complete_lane_change_outputs([event], {1: track})
    assert event['from_lane'] == 'L1'
    assert event['to_lane'] == 'L2'
    assert event['lane_match_quality'] == 'verified'


def test_post_match_does_not_fill_a_quality_gap_from_old_lane_history():
    from utils_local.model_outputs import complete_lane_change_outputs
    event = {'track_id': 1, 'direction': 'left', 'start_time_sec': 5, 'end_time_sec': 11}
    track = SimpleNamespace(lane_history=[('L1', 4), ('L2', 11)], point_quality_lineage=[
        {'timestamp_sec': 5, 'matched_lane_key': None, 'road_match_quality': 'missing'},
        {'timestamp_sec': 11, 'matched_lane_key': 'L2', 'road_match_quality': 'verified'}])
    complete_lane_change_outputs([event], {1: track})
    assert event['from_lane'] is None
    assert event['to_lane'] == 'L2'


def test_road_failure_preserves_older_point_quality_and_clears_only_current_point():
    from nodes.RoadMapMatchingNode import RoadMapMatchingNode
    old = {'timestamp_sec': 1, 'matched_lane_key': 'L1', 'road_match_quality': 'verified'}
    track = SimpleNamespace(point_quality_lineage=[old.copy()])
    RoadMapMatchingNode._clear_road_fields(track, 'missing', 2)
    assert track.point_quality_lineage[0] == old
    RoadMapMatchingNode._clear_road_fields(track, 'missing', 1)
    assert track.point_quality_lineage[0]['matched_lane_key'] is None
