"""Acceptance regressions for durable points and direction-independent behaviors."""
import hashlib
import pickle
import struct

import pytest

from scripts.rebuild_egress_points import rebuild
from services.MissionTrajectoryArchive import _derive_maneuvers
from services.PipelineEgress import DeltaTracks, POINT_FIELDS


def packet_rows(track='a', start=0, count=1):
    arrays = {}
    for field in POINT_FIELDS:
        if field in {'trajectory_timestamps_sec', 'trajectory_frame_nums'}:
            arrays[field] = list(range(start, start + count))
        elif field == 'point_quality_lineage':
            arrays[field] = [{} for _ in range(count)]
        else:
            arrays[field] = [[float(i), 0.0] for i in range(start, start + count)]
    return {'track_id': track, 'start': start, 'arrays': arrays}


def journal_bytes(rows):
    payload = pickle.dumps(('points_batch', rows))
    packet = pickle.dumps(('tracker', 1, hashlib.sha256(payload).hexdigest(), payload))
    return struct.pack('!Q', len(packet)) + packet


def test_rebuild_is_offline_preserves_source_and_rejects_existing_destination(tmp_path):
    source = tmp_path / 'pending.packets'
    content = journal_bytes([packet_rows(count=150)])
    source.write_bytes(content)
    result = rebuild(source, tmp_path / 'recovered')
    assert result['records'] == 1
    assert result['open_tracks'] == 1
    assert result['business_messages_published'] == 0
    assert source.read_bytes() == content
    with pytest.raises(FileExistsError):
        rebuild(source, tmp_path / 'recovered')


def test_rebuild_does_not_silently_accept_truncated_journal(tmp_path):
    source = tmp_path / 'pending.packets'
    source.write_bytes(journal_bytes([packet_rows()])[:-1])
    with pytest.raises(ValueError, match='truncated'):
        rebuild(source, tmp_path / 'recovered')
    assert not (tmp_path / 'recovered/recovery.json').exists()


def test_combined_blocks_preserve_all_fields_and_detect_corruption(tmp_path):
    store = DeltaTracks(tmp_path)
    try:
        store.append_batch([packet_rows('a', 0, 200), packet_rows('b', 0, 150)])
        store.append_batch([packet_rows('a', 200, 2)])
        for field in POINT_FIELDS:
            assert list(store.rows['a'][field]) == packet_rows('a', 0, 202)['arrays'][field]
        store.blocks.stream.seek(42)
        store.blocks.stream.write(b'X')
        store.blocks.stream.flush()
        with pytest.raises(ValueError, match='checksum'):
            list(store.rows['a']['trajectory_px'])
    finally:
        store.blocks.close()
        store.disk.close()


def test_archived_lane_change_has_mission_clock_and_source_geometry():
    points = [{'enu_m': [float(t), float(min(4, max(0, t - 4)))],
               'gcj02': [117 + t / 100000, 36.7], 'source_timestamp_sec': 100 + t,
               'offset_ms': t * 1000, 'frame_num': t * 30, 'quality': {}} for t in range(12)]
    changes = [b for b in _derive_maneuvers(points) if b['kind'] == 'lane_change']
    assert len(changes) == 1
    assert 0 <= changes[0]['start_offset_ms'] < changes[0]['end_offset_ms'] == 11000
    assert changes[0]['evidence']['position_enu_m'] in [p['enu_m'] for p in points]
    assert changes[0]['evidence']['direction'] == 'left'
