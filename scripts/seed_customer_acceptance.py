#!/usr/bin/env python3
"""Idempotent local customer scenarios; provenance stays in the private CSV ledger."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import requests


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--output', default='output/customer-acceptance-20261106')
    args = parser.parse_args()
    if args.base_url not in {'http://127.0.0.1:8000', 'http://localhost:8000'}:
        raise SystemExit('This data preparation command is local-only')
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    session = requests.Session()

    def call(method, path, **kwargs):
        response = session.request(method, args.base_url + '/api/v1' + path, timeout=60, **kwargs)
        response.raise_for_status()
        return response.json()

    auth = call('POST', '/auth/login', json={
        'username': os.environ.get('ACCEPTANCE_USERNAME', 'admin'),
        'password': os.environ.get('ACCEPTANCE_PASSWORD', 'admin123'),
    })
    session.headers['Authorization'] = 'Bearer ' + auth['access_token']
    conflicts = call('GET', '/trajectories/INT_camera_1/conflicts', params={'period': 'all', 'limit': 50})
    event = next(row for row in conflicts if row.get('evidence_status') == 'complete' and len(row.get('evidence_refs', [])) >= 2)
    evidence, ledger = [], []
    for ref in event['evidence_refs']:
        response = session.get(args.base_url + ref['url'], timeout=60)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != ref['sha256']:
            raise ValueError('Evidence SHA mismatch')
        evidence.append({'kind': 'frame', 'storage_key': ref['storage_key'], 'sha256': ref['sha256'],
                         'size_bytes': len(response.content), 'media_type': response.headers['Content-Type'].split(';')[0],
                         'metadata': {'source_evidence_id': ref['id'], 'source_profile_id': event.get('source_profile_id'),
                                      'validation_fixture': True}})
    zones = call('GET', '/enforcement/zones')
    zone = next((row for row in zones if row['name'] == '小清河北路交通观测区'), None)
    if zone is None:
        zone = call('POST', '/enforcement/zones', json={'name': '小清河北路交通观测区', 'zone_type': 'speed_observation',
            'coordinate_system': 'ENU', 'geometry': {'type': 'Polygon', 'coordinates': [[[-30,-30],[30,-30],[30,30],[-30,30],[-30,-30]]]}})
    rules = call('GET', '/enforcement/rules')
    rule = next((row for row in rules if row['name'] == '区域速度与停留观测'), None)
    if rule is None:
        rule = call('POST', '/enforcement/rules', json={'name': '区域速度与停留观测', 'zone_id': zone['id'],
            'clue_type': 'speed_observation', 'definition': {'mode': 'fact_only', 'max_speed_kmh': 40, 'min_dwell_sec': 30}})
    truck_rule = next((row for row in rules if row['name'] == '区域货车观测'), None)
    if truck_rule is None:
        truck_rule = call('POST', '/enforcement/rules', json={'name': '区域货车观测', 'zone_id': zone['id'],
            'clue_type': 'truck_restriction', 'definition': {'mode': 'fact_only', 'vehicle_class': 'truck'}})
    for index, status in enumerate(('pending', 'reviewed_confirmed', 'reviewed_rejected', 'pending'), 1):
        selected_rule = truck_rule if index == 4 else rule
        identity = f'acceptance-20261106-speed-{index}'
        body = {'source_event_id': identity, 'idempotency_key': identity, 'occurred_at': '2026-11-06T01:00:00Z',
                'inter_id': 'INT_camera_1', 'track_id': f'ACCEPT-20261106-{index}',
                'vehicle_class': 'truck' if index in (1, 4) else 'non_truck' if index == 2 else 'unknown',
                'class_confidence': 0.91 if index != 3 else 0.5, 'clue_type': selected_rule['clue_type'],
                'zone_id': zone['id'], 'zone_version': f"candidate-r{zone['revision']}",
                'rule_id': selected_rule['id'], 'rule_version': f"candidate-r{selected_rule['revision']}",
                'video_speed_kmh': 42, 'video_speed_method': 'acceptance_scenario', 'video_speed_quality': 'unverified',
                'matched_facts': {'validation_fixture': True, 'detected_enforcement_clue': False,
                                  'configured_limit_kmh': 40, 'speed_kmh': 42},
                'validation_fixture': True, 'quality_status': 'unverified', 'evidence': evidence}
        clue = call('POST', '/enforcement/clues', json=body)
        if status != 'pending' and clue['review_status'] == 'pending':
            clue = call('POST', f"/enforcement/clues/{clue['id']}/review", json={
                'review_status': status, 'expected_revision': clue['review_revision'],
                'reason': '完成材料完整性和业务流程核对' if status == 'reviewed_confirmed' else '分类质量不足，退回核查'})
        ledger.append({'object_id': clue['id'], 'source_event_id': identity, 'origin': 'constructed',
            'method': '确定性速度/货车场景；证据复用真实冲突画面，画面不证明该候选事件',
            'source_profile_id': event.get('source_profile_id'), 'source_pipeline_id': event.get('pipeline_id'),
            'evidence_sha256': '|'.join(ref['sha256'] for ref in evidence),
            'limitations': '仅客户操作流程验收；不计真实检出率、测速精度或违法认定', 'review_status': clue['review_status']})
    tasks = call('GET', '/survey-tasks')
    task = next((row for row in tasks if row.get('external_task_id') == 'ACCEPT-20261106-SURVEY'), None)
    if task is None:
        task = call('POST', '/survey-tasks', json={'title': '小清河北路现场测绘',
            'scene_location': '小清河北路与水屯路路口', 'external_task_id': 'ACCEPT-20261106-SURVEY',
            'source': 'local', 'owner_name': '交通技术复核组'})
    if task['status'] == 'created':
        task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'start_precheck', 'expected_revision': task['revision']})
    if task['status'] in {'prechecking', 'precheck_failed'}:
        task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'complete_precheck', 'expected_revision': task['revision'],
            'checklist': dict.fromkeys(['task_context', 'operator_authorized', 'site_command_confirmed', 'device_ready', 'storage_ready'], True)})
    batches = call('GET', f"/survey-tasks/{task['id']}/capture-batches")
    if task['status'] in {'ready', 'collecting'} and not batches:
        call('POST', f"/survey-tasks/{task['id']}/capture-batches/import", json={'source_profile_id': 'SRC-INTER-XQH-0403-PM'},
             headers={'Idempotency-Key': 'ACCEPT-20261106-SURVEY-import'})
    task = call('GET', f"/survey-tasks/{task['id']}")
    batches = call('GET', f"/survey-tasks/{task['id']}/capture-batches")
    ready = next((batch for batch in batches if batch['status'] in {'ready', 'degraded', 'selected'}), None)
    if ready and task['status'] == 'collecting':
        task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'select_batch', 'batch_id': ready['id'], 'expected_revision': task['revision']})
    if task['status'] in {'measuring', 'returned'}:
        frames = call('GET', f"/survey-tasks/{task['id']}/frames")
        frame = next(frame for frame in frames if frame['has_metric_transform'])
        existing = call('GET', f"/survey-tasks/{task['id']}/measurements")
        if not existing:
            for kind, geometry in [('line', [[100, 100], [200, 100]]), ('area', [[250, 200], [350, 200], [350, 300], [250, 300]])]:
                call('POST', f"/survey-tasks/{task['id']}/measurements", json={'frame_id': frame['id'], 'geometry_type': kind,
                     'category': '现场距离' if kind == 'line' else '现场范围', 'image_geometry': geometry},
                     headers={'Idempotency-Key': f'ACCEPT-20261106-measure-{kind}'})
        annotations = call('GET', f"/survey-tasks/{task['id']}/annotations")
        for index, category in enumerate(('车辆', '痕迹', '散落物')):
            if not any(row['category'] == category for row in annotations):
                x = 100 + index * 150
                call('POST', f"/survey-tasks/{task['id']}/annotations", json={'frame_id': frame['id'], 'category': category,
                    'image_geometry': [[x, 400], [x + 60, 400], [x + 60, 450], [x, 450]], 'source': 'manual'},
                    headers={'Idempotency-Key': f'ACCEPT-20261106-annotation-{index}'})
        if task['status'] == 'measuring':
            task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'submit_review', 'expected_revision': task['revision']})
            task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'return', 'return_type': 'measurement',
                        'reason': '补充对象分类及版本记录', 'expected_revision': task['revision']})
        if task['status'] == 'returned':
            # Current state machine resumes through selecting the same valid batch.
            task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'select_batch', 'batch_id': ready['id'], 'expected_revision': task['revision']})
            task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'submit_review', 'expected_revision': task['revision']})
    if task['status'] == 'pending_review':
        task = call('POST', f"/survey-tasks/{task['id']}/actions", json={'action': 'approve_review', 'expected_revision': task['revision'],
             'checklist': dict.fromkeys(['task_and_location', 'source_materials', 'coordinate_chain', 'measurements', 'edit_history', 'quality_status'], True)})
    if task['status'] == 'technical_reviewed':
        reports = call('GET', f"/survey-tasks/{task['id']}/reports")
        if not reports:
            call('POST', f"/survey-tasks/{task['id']}/reports", headers={'Idempotency-Key': 'ACCEPT-20261106-report'})
    ledger.append({'object_id': task['id'], 'source_event_id': 'ACCEPT-20261106-SURVEY', 'origin': 'real_material_workflow_fixture',
        'method': '真实视频/SRT导入；作业前置确认仅为本机验收流程输入，不代表现场授权',
        'source_profile_id': 'SRC-INTER-XQH-0403-PM', 'source_pipeline_id': '', 'evidence_sha256': '',
        'limitations': '固定像素几何及类别为构造输入；不代表画面真实事故对象、现场授权或测量精度', 'review_status': task['status']})
    path = out / '验收数据来源记录.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(ledger[0]))
        writer.writeheader()
        writer.writerows(ledger)
    (out / 'data-summary.json').write_text(json.dumps({'zone': zone['id'], 'rule': rule['id'], 'clues': [r['object_id'] for r in ledger if r['object_id'].startswith('CLUE-')], 'survey_task': task['id']}, indent=2))
    print(json.dumps({'rows': len(ledger), 'ledger': str(path)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
