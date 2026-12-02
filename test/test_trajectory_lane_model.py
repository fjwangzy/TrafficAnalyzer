import json

import numpy as np
import pytest

from elements.FrameElement import FrameElement
from elements.TrackElement import TrackElement
from nodes.LaneChangeDetectionNode import LaneChangeDetectionNode
from nodes.RoadMapMatchingNode import RoadMapMatchingNode
from services.MissionTrajectoryArchive import MissionTrajectoryArchive, _derive_maneuvers
from utils_local.lane_change import detect_lane_change
from utils_local.trajectory_lanes import TrajectoryLaneModel


def observations(dx=0, dy=0, scale=1):
    return [(scale * (t + dx), scale * (min(4, max(0, t - 4)) + dy), float(t)) for t in range(12)]


def infer(model, rows=None, support='a', space='ENU'):
    rows = rows or observations()
    fact = detect_lane_change(rows, min_lateral_displacement=2 if space == 'ENU' else 12)
    return model.infer(rows, fact, space=space, support=support)


def test_bands_cluster_across_vehicles_with_stable_ids_without_a_map():
    model = TrajectoryLaneModel(scope='mission')
    first = infer(model)
    duplicate = infer(model)
    assert duplicate['lane_inference_confidence'] == first['lane_inference_confidence']
    second = infer(model, observations(dx=3, dy=.1), support='b')
    assert (first['from_lane'], first['to_lane']) == (second['from_lane'], second['to_lane'])
    assert first['from_lane'] != first['to_lane']
    assert second['lane_inference_confidence'] > first['lane_inference_confidence']
    assert second['lane_source'] == 'trajectory_inference'
    assert second['lane_match_quality'] == 'inferred'
    assert second['lane_inference']['before']['support_tracks'] == 2


def test_model_restore_and_parameter_mismatch(tmp_path):
    archive = MissionTrajectoryArchive(tmp_path)
    before = infer(archive.lane_model('mission'))
    archive.save_lane_model('mission')
    state_path = tmp_path / 'mission' / 'trajectory-lanes.json'
    stamp = state_path.stat().st_mtime_ns
    infer(archive.lane_model('mission'))
    archive.save_lane_model('mission')
    assert state_path.stat().st_mtime_ns == stamp
    restored = MissionTrajectoryArchive(tmp_path)
    after = infer(restored.lane_model('mission'), observations(dx=2), support='b')
    assert before['from_lane'] == after['from_lane']
    assert before['to_lane'] == after['to_lane']
    with pytest.raises(ValueError, match='parameters'):
        TrajectoryLaneModel({'merge_distance_m': .5}, scope='mission', state=json.loads(json.dumps(archive.lane_model('mission').state())))


def test_opposite_directions_and_coordinate_spaces_do_not_merge():
    model = TrajectoryLaneModel()
    east = infer(model)
    west_rows = [(-x, -y, t) for x, y, t in observations()]
    west = infer(model, west_rows, support='b')
    pixel = infer(model, observations(scale=10), support='c', space='hover_pixels')
    assert len({east['from_lane'], east['to_lane'], west['from_lane'], west['to_lane'], pixel['from_lane'], pixel['to_lane']}) == 6


def test_capacity_is_bounded_and_failed_transition_does_not_allocate():
    model = TrajectoryLaneModel({'max_lanes': 2})
    infer(model)
    before = json.dumps(model.state(), sort_keys=True)
    result = infer(model, observations(dy=20), support='b')
    assert result['from_lane'] is None and result['to_lane'] is None
    assert json.dumps(model.state(), sort_keys=True) == before


def test_online_road_off_does_not_erase_inferred_outputs(monkeypatch):
    monkeypatch.setenv('ROAD_FEATURES_ENABLED', 'false')
    monkeypatch.delenv('RUNTIME_MAP_BUNDLE_JSON', raising=False)
    track = TrackElement(7, 0)
    track.trajectory_output_eligible = True
    track.position_history_enu_m = observations()
    frame = FrameElement('test', np.zeros((32, 32, 3)), 11, 110, {})
    frame.active_tracks = frame.mature_tracks = {7: track}
    frame = LaneChangeDetectionNode({}).process(frame)
    frame = RoadMapMatchingNode({}).process(frame)
    event = frame.lane_change_events[0]
    assert not frame.road_analytics_eligible
    assert event['lane_match_quality'] == 'inferred'
    assert event['from_lane'] and event['to_lane']


def test_online_history_survives_speed_history_trimming():
    track = TrackElement(7, 0)
    track.trajectory_output_eligible = True
    node = LaneChangeDetectionNode({})
    events = []
    for t in np.arange(0, 11.1, .1):
        track.position_history_enu_m = [p for p in ([(float(x), float(min(4, max(0, x - 4))), float(x)) for x in np.arange(0, t + .05, .1)])][-15:]
        frame = FrameElement('test', np.zeros((8, 8, 3)), float(t), t * 10, {})
        frame.mature_tracks = frame.active_tracks = {7: track}
        events.extend(node.process(frame).lane_change_events)
    assert events
    assert events[0]['from_lane'] != events[0]['to_lane']
    assert len(node._histories[7][1]) <= node.history_limit


def test_archive_hover_pixel_inference_does_not_create_world_coordinates():
    points = [{'enu_m': None, 'pixel': [x, y], 'source_timestamp_sec': t, 'offset_ms': round(t * 1000),
               'quality': {'flight_phase': 'hover_verified'}} for x, y, t in observations(scale=10)]
    event = next(item for item in _derive_maneuvers(points) if item['kind'] == 'lane_change')
    assert event['evidence']['lane_inference']['coordinate_system'] == 'hover_pixels'
    assert event['evidence']['position_enu_m'] is None
    for point in points:
        point['quality']['flight_phase'] = 'cruise'
    assert not [item for item in _derive_maneuvers(points) if item['kind'] == 'lane_change']


def test_lost_track_not_inferred_from_stale_history():
    track = TrackElement(7, 0)
    track.position_history_enu_m = observations()
    track.current_observation_timestamp_sec = 11
    frame = FrameElement('test', np.zeros((8, 8, 3)), 12, 120, {})
    frame.mature_tracks = {7: track}
    assert not LaneChangeDetectionNode({}).process(frame).lane_change_events


def test_retired_track_history_and_emission_state_are_released():
    node = LaneChangeDetectionNode({})
    node._emitted_end_by_track[7] = 11
    frame = FrameElement('test', np.zeros((8, 8, 3)), 12, 120, {})
    frame.mature_tracks = {}
    node.process(frame)
    assert not node._histories and not node._emitted_end_by_track


def test_hover_pixel_bands_are_isolated_between_flight_reference_frames():
    model = TrajectoryLaneModel()
    rows = observations(scale=10)
    fact = detect_lane_change(rows, min_lateral_displacement=12)
    first = model.infer(rows, fact, space='hover_pixels', support='a', reference='hover-1')
    second = model.infer(rows, fact, space='hover_pixels', support='b', reference='hover-2')
    assert first['from_lane'] != second['from_lane']
    assert first['to_lane'] != second['to_lane']


def test_non_integer_video_rate_windows_do_not_require_exact_two_second_samples():
    rows = [(float(t), float(np.clip(t - 4, 0, 4)), float(t)) for t in np.arange(0, 11, 3 / 29.97)]
    fact = detect_lane_change(rows, min_lateral_displacement=2)
    result = TrajectoryLaneModel().infer(rows, fact)
    assert result['from_lane'] and result['to_lane']
    assert 0 < result['lane_inference_confidence'] <= 1


def test_missing_persisted_model_does_not_silently_renumber(tmp_path):
    archive = MissionTrajectoryArchive(tmp_path)
    infer(archive.lane_model('mission'))
    archive.save_lane_model('mission')
    (tmp_path / 'mission' / 'trajectory-lanes.json').unlink()
    with pytest.raises(ValueError, match='missing'):
        MissionTrajectoryArchive(tmp_path).lane_model('mission')
