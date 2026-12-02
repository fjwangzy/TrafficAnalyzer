#!/usr/bin/env python3
"""Bounded local Kafka/PG/UI acceptance input; constructed source stays in CSV."""
import argparse
import csv
import json
from pathlib import Path
import sys
import time

import requests
from kafka import KafkaProducer
from kafka.admin import KafkaAdminClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.MissionTrajectoryArchive import MissionTrajectoryArchive  # noqa: E402
from utils_local.coordinates import enu_to_gcj02  # noqa: E402
from utils_local.message_identity import seal_payload  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish-local', action='store_true')
    args = parser.parse_args()
    out = ROOT / 'output/trajectory-lanes-20261113'
    out.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    api = 'http://127.0.0.1:8000/api/v1'
    response = session.post(api + '/auth/login', json={'username': 'admin', 'password': 'admin123'}, timeout=10)
    response.raise_for_status()
    session.headers['Authorization'] = 'Bearer ' + response.json()['access_token']
    inter = next(item for item in session.get(api + '/dashboard/intersections').json()['items'] if item['name'] == '小清河北路与水屯路路口')
    existing = session.get(api + f"/trajectories/{inter['id']}/replay-missions").json()['items']
    source_id = next(item['source_profile_id'] for item in existing if item['source_profile_id'])
    anchor = [inter['center_gcj02']['longitude'], inter['center_gcj02']['latitude']]
    mission = 'MSN-ACCEPT-TRAJECTORY-LANES-20261113-UI'
    cached_manifest = out / 'archive' / mission / 'manifest.json'
    if cached_manifest.exists():
        source_id = json.loads(cached_manifest.read_text())['source_profile_id']
    archive = MissionTrajectoryArchive(out / 'archive', sampling_policy={'enabled': True})
    if not (out / 'archive' / mission / 'sealed.json').exists():
        archive.begin_mission(mission_id=mission, source_profile_id=source_id, intersection_id=inter['id'])
        for n in range(3):
            enu = [[float(t + n * 2), float((min(4, max(0, t - 4)) if n < 2 else 4 - min(4, max(0, t - 4))) + n * .1)] for t in range(12)]
            archive.record_segment(mission_id=mission, source_profile_id=source_id, intersection_id=inter['id'], segment={
                'track_id': n + 1, 'termination_reason': 'natural_eof', 'vehicle_class': 'motor',
                'yolo_class_name': 'car', 'yolo_class_id': 3, 'road_analytics_eligible': False, 'road_match_quality': 'missing',
                'trajectory_px': [[200 + 80 * x, 300 - 20 * y] for x, y in enu],
                'trajectory_timestamps_sec': [float(t) for t in range(12)], 'trajectory_frame_nums': [30 * t for t in range(12)],
                'trajectory_enu_m': enu, 'trajectory_gcj02': [list(enu_to_gcj02(x, y, anchor)) for x, y in enu],
                'point_quality_lineage': [{'tracking_quality': 'unverified', 'road_match_quality': 'missing'} for _ in enu],
            })
    sealed = archive.seal_mission(mission, termination_reason='natural_eof', ended_at='2026-11-13T00:00:11+00:00')
    envelopes = []
    def envelope(kind, key, data):
        return seal_payload({'transport_version': 'uav-fixed/v2', 'storage_profile': 'replay_v2',
            'message_id': key, 'msg_type': kind, 'schema_version': kind + '/replay-v2',
            'source_system': 'uav_traffic_analyzer_ai', 'produced_at': '2026-11-13T00:00:11Z',
            'occurred_at': '2026-11-13T00:00:11Z', 'inter_id': inter['id'], 'intersection_id': inter['id'],
            'quality_status': 'unverified', 'data': {'mission_id': mission, 'source_profile_id': source_id,
                'pipeline_id': 'pipe-accept-trajectory-lanes-20261113', 'run_id': mission, **data}})
    for journey in sealed['journeys']:
        for behavior in journey['maneuvers']:
            if behavior['kind'] == 'lane_change':
                if behavior['evidence']['lane_match_quality'] != 'inferred':
                    raise ValueError('no inferred lane transition')
        envelopes.append(('uav_track_complete', envelope('uav_track_complete', mission + ':track:' + journey['track_id'], journey)))
    metadata = {key: value for key, value in sealed.items() if key != 'journeys'}
    envelopes.append(('uav_missions', envelope('uav_replay_mission', mission + ':sealed', metadata)))
    if (out / 'messages.json').exists():
        previous = json.loads((out / 'messages.json').read_text())
        previous_id = previous[0][1]['data']['mission_id']
        previous_path = out / f'messages-{previous_id}.json'
        if not previous_path.exists():
            previous_path.write_text(json.dumps(previous, ensure_ascii=False, indent=2))
    (out / 'messages.json').write_text(json.dumps(envelopes, ensure_ascii=False, indent=2))
    ledger_path = out / '验收数据来源记录.csv'
    recorded = []
    if ledger_path.exists():
        with ledger_path.open(encoding='utf-8-sig', newline='') as f:
            recorded = list(csv.reader(f))
    if not recorded:
        recorded = [['mission_id', 'origin', 'method', 'limitations']]
    if not any(row[0] == mission for row in recorded[1:]):
        recorded.append([mission, 'constructed', '3条确定性ENU轨迹，左换道两条/右换道一条；真实执行归档/采样/推断后发布本机Kafka',
                         '位置/时间/轨迹为构造输入；路口标识仅供页面归属，不输入路网几何；不证明原视频车辆换道或正式精度'])
    with ledger_path.open('w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows(recorded)
    if not args.publish_local:
        print('prepared local scenario; pass --publish-local to persist')
        return
    admin = KafkaAdminClient(bootstrap_servers='127.0.0.1:9092')
    try:
        if not {'uav_track_complete', 'uav_missions'}.issubset(admin.list_topics()):
            raise ValueError('required fixed topics missing; explicit init-kafka is required')
    finally:
        admin.close()
    producer = KafkaProducer(bootstrap_servers='127.0.0.1:9092', value_serializer=lambda value: json.dumps(value).encode())
    try:
        for topic, payload in envelopes:
            producer.send(topic, value=payload, key=payload['message_id'].encode()).get(timeout=20)
        producer.flush()
    finally:
        producer.close()
    for _ in range(30):
        response = session.get(api + f"/trajectories/{inter['id']}/replay", params={'mission_id': mission,
            'cursor_sec': 11, 'window_sec': 11, 'max_points': 1000}, timeout=10)
        if response.ok and len(response.json().get('tracks', [])) == 3:
            result = response.json()
            (out / 'replay-api.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
            facts = [b['evidence'] for track in result['tracks'] for b in track.get('maneuvers', []) if b['kind'] == 'lane_change']
            if len(facts) != 3 or not all(b['from_lane'] and b['to_lane'] for b in facts):
                raise ValueError('missing persisted inferred lane outputs')
            print(json.dumps({'mission_id': mission, 'intersection_id': inter['id'], 'tracks': 3, 'lane_changes': len(facts),
                              'directions': [b['direction'] for b in facts]}, ensure_ascii=False))
            return
        time.sleep(.5)
    raise RuntimeError('local Kafka/PG replay confirmation timed out')


if __name__ == '__main__':
    main()
