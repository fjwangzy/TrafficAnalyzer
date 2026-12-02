#!/usr/bin/env python3
"""Explicitly constructed conflict/cadence positives; not video accuracy truth."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def sequence(interval, valid_frames, *, state_interval=1, speed_interval=1):
    from test.test_tcc_diagnostics import _config, _frame, _high_angle_xqh_pair
    from nodes.ConflictDetectionNode import ConflictDetectionNode
    from utils_local.analytics_schedule import AnalyticsScheduler

    scheduler = AnalyticsScheduler(
        {
            "analytics_schedule": {
                "conflict_interval_frames": interval,
                "state_interval_frames": state_interval,
                "speed_interval_frames": speed_interval,
            }
        }
    )
    node = ConflictDetectionNode(_config())
    events = []
    for i in range(16):
        motor, other = _high_angle_xqh_pair()
        f = _frame(motor, other)
        f.timestamp = 20.0 + i * 0.1
        # Only selected frames have fresh observations, e.g. brief visibility.
        motor.current_observation_timestamp_sec = (
            f.timestamp if i in valid_frames else f.timestamp - 0.2
        )
        other.current_observation_timestamp_sec = (
            motor.current_observation_timestamp_sec
        )
        scheduler.apply(f)
        node.process(f)
        events.extend(
            {"processed_frame": i + 1, "event": event} for event in f.conflict_events
        )
    return events


def main():
    from utils_local.conflict_comparison import compare_conflict_events

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "scope": "constructed TCC fixtures, same pair and prediction family, scenario/TTC need not be identical",
        "cases": {},
    }
    for name, frames in [
        ("sustained_positive", set(range(1, 12))),
        ("brief_visible_positive", {1}),
    ]:
        baseline = sequence(1, frames)
        assert baseline, name
        report["cases"][name] = {
            str(n): compare_conflict_events(baseline, sequence(n, frames), 5)
            for n in (1, 2, 3, 5)
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
