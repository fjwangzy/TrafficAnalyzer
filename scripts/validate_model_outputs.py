#!/usr/bin/env python3
"""Local bounded output-contract scenario. Retains explicit fixture provenance."""
import csv
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nodes.EnforcementDetectionNode import EnforcementDetectionNode  # noqa: E402


def main():
    out = ROOT / 'output/model-outputs-20261113'
    out.mkdir(parents=True, exist_ok=True)
    base = 'http://127.0.0.1:8000/api/v1'
    s = requests.Session()
    r = s.post(base + '/auth/login', json={'username': 'admin', 'password': 'admin123'}, timeout=10)
    r.raise_for_status()
    s.headers['Authorization'] = 'Bearer ' + r.json()['access_token']
    existing = s.get(base + '/enforcement/clues', timeout=10).json()
    origin = next(row for row in existing if row.get('source_event_id') == 'acceptance-20261106-speed-1')
    detail = s.get(base + '/enforcement/clues/' + origin['id'], timeout=10).json()
    evidence = [{key: item[key] for key in ('kind', 'storage_key', 'sha256', 'media_type', 'size_bytes', 'metadata')}
                for item in detail['evidence']]
    legacy = {**detail, 'evidence': evidence}
    # The extension must not change old identity hashes when its fields are absent.
    retry = s.post(base + '/enforcement/clues', json=legacy, timeout=10)
    retry.raise_for_status()
    assert retry.json()['id'] == origin['id']
    track = SimpleNamespace(trajectory_gcj02=[], trajectory_enu_m=[[1, 2], [2, 3], [3, 4]],
        trajectory_timestamps_sec=[13, 14, 15], vehicle_class_confidence=.91, yolo_model_id='contract-scenario')
    fact = EnforcementDetectionNode({})._fact(
        {'id': origin['rule_id'], 'version': origin['rule_version'], 'clue_type': 'speed_observation',
         'definition': {'alert_level': 'warning'}},
        {'id': origin['zone_id'], 'version': origin['zone_version'], 'name': '小清河北路交通观测区'},
        track, 131113, 'truck', 15, {'speed_kmh': 42, 'configured_limit_kmh': 40})
    body = {**fact, 'source_event_id': 'acceptance-20261113-model-output-v1',
        'idempotency_key': 'acceptance-20261113-model-output-v1', 'occurred_at': '2026-11-13T00:00:00Z',
        'inter_id': origin['inter_id'], 'validation_fixture': True, 'evidence': evidence}
    r = s.post(base + '/enforcement/clues', json=body, timeout=10)
    r.raise_for_status()
    result = s.get(base + '/enforcement/clues/' + r.json()['id'], timeout=10)
    result.raise_for_status()
    payload = result.json()
    assert payload['position']['coordinates'] == [3, 4]
    assert len(payload['trajectory']['points']) == 3
    assert payload['alert_level'] == 'warning'
    assert payload['platform_linkage']['status'] == 'blocked'
    (out / 'enforcement-api.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    with (out / '验收数据来源记录.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['object_id', 'origin', 'method', 'source_evidence', 'limitations'])
        writer.writerow([payload['id'], 'constructed', 'ENU三点/速度/时间为确定性接口场景，调用模型输出函数；复用原证据，不代表该事件实拍',
            '|'.join(item['sha256'] for item in evidence), '仅输出契约与页面验证，不计真实检测/位置/速度精度或平台成功联动'])
    print(json.dumps({'event_id': payload['id'], 'legacy_identity_preserved': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
