#!/usr/bin/env python3
"""Rebuild a derived point index from a trusted local journal into a NEW directory.

Never publishes Kafka messages or changes the failed run. Use retained outbox and
receipt reconciliation separately for authorized compensation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import pickle
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.PipelineEgress import DeltaTracks, plain


def rebuild(source, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    tracks = DeltaTracks(destination)
    sequences, hashes, count, closed_count = {}, {}, 0, 0
    recovered = (destination / "recovered-tracks.ndjson").open("x")
    try:
        with Path(source).open('rb') as stream:
            while header := stream.read(8):
                if len(header) != 8:
                    raise ValueError('truncated journal header')
                size = struct.unpack('!Q', header)[0]
                if not 0 < size <= 128 * 1024 * 1024:
                    raise ValueError('journal record size exceeds recovery budget')
                raw = stream.read(size)
                if len(raw) != size:
                    raise ValueError('truncated journal record')
                role, seq, checksum, payload = pickle.loads(raw)
                if role not in {'tracker', 'show'} or type(seq) is not int or seq < 1:
                    raise ValueError('invalid journal identity')
                if hashlib.sha256(payload).hexdigest() != checksum:
                    raise ValueError('journal checksum mismatch')
                key = role, seq
                if key in hashes:
                    if hashes[key] != checksum:
                        raise ValueError('journal identity conflict')
                    continue
                if seq != sequences.get(role, 0) + 1:
                    raise ValueError('journal sequence gap')
                hashes[key], sequences[role] = checksum, seq
                kind, data = pickle.loads(payload)
                allowed = {'tracker': {'points_batch', 'close', 'discard', 'frame', 'frame_delta', 'eof', 'abort'},
                           'show': {'render', 'eof', 'abort'}}
                if kind not in allowed[role]:
                    raise ValueError('journal role/kind mismatch')
                if kind == 'points_batch':
                    if sum(len(row['arrays']['trajectory_px']) for row in data) > 1024:
                        raise ValueError('oversized point batch')
                    tracks.append_batch(data)
                elif kind == 'close':
                    tracks.finish(data)
                    row = tracks.closed.pop(data["track_id"])
                    recovered.write(json.dumps(plain(row), separators=(",", ":")) + "\n")
                    closed_count += 1
                elif kind == 'discard':
                    row = tracks.rows.pop(data['track_id'], None)
                    if row is None or len(row['trajectory_px']) != data['point_count']:
                        raise ValueError('discard point count mismatch')
                    tracks.discarded_ids.add(data['track_id'])
                count += 1
        summary = {'status': 'rebuilt', 'records': count, 'sequences': sequences,
                   'open_tracks': len(tracks.rows), 'closed_tracks': closed_count,
                   'source': str(Path(source).resolve()), 'business_messages_published': 0}
        (destination / 'recovery.json').write_text(json.dumps(summary, indent=2))
        return summary
    finally:
        recovered.close()
        tracks.blocks.close()
        tracks.disk.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trusted_local_journal')
    parser.add_argument('new_output_directory')
    args = parser.parse_args()
    print(json.dumps(rebuild(args.trusted_local_journal, args.new_output_directory)))
