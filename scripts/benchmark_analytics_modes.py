#!/usr/bin/env python3
"""Fixed-detection, real-frame node comparison. Never publishes or touches a DB."""

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app-root", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--video", type=Path, required=True)
    p.add_argument("--telemetry", type=Path, required=True)
    p.add_argument("--telemetry-kind", choices=["srt", "file"], default="srt")
    p.add_argument("--time-offset", type=float)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--intervals", default="1,1,1")
    p.add_argument(
        "--motion", choices=["always_visual", "auto_hover_off"], default="always_visual"
    )
    p.add_argument("--lane-change", choices=["true", "false"], default="true")
    p.add_argument("--frames", type=int, default=360)
    args = p.parse_args()
    if args.telemetry_kind == "file" and args.time_offset is None:
        p.error("--time-offset is required for recorded file telemetry")
    root = args.app_root.resolve()
    sys.path.insert(0, str(root))
    import cv2
    import numpy as np
    from hydra import initialize_config_dir, compose
    from omegaconf import OmegaConf
    from utils_local.detection_trace import DetectionTrace
    from nodes.VideoReader import VideoReader

    state, speed, conflict = map(int, args.intervals.split(","))
    os.environ.update(
        VIDEO_SRC=str(args.video.resolve()),
        FRAME_STRIDE="3",
        CAMERA_ID="19003",
        TOPIC_NAME="uav_statistics",
        ROAD_FEATURES_ENABLED="true",
        PIPELINE_EGRESS_ENABLED="false",
    )
    with initialize_config_dir(config_dir=str(root / "configs"), version_base=None):
        cfg = OmegaConf.to_container(compose(config_name="app_config"), resolve=True)
    cfg["analytics_schedule"] = dict(
        state_interval_frames=state,
        speed_interval_frames=speed,
        conflict_interval_frames=conflict,
    )
    if min(state, speed, conflict) < 1:
        raise ValueError("intervals must be positive")
    cfg["flight_motion"]["compensation_policy"] = args.motion
    cfg["lane_change_detection"]["enabled"] = args.lane_change == "true"
    cfg["pipeline"]["send_info_kafka"] = False
    cfg["telemetry"].update(
        enabled=True,
        source=args.telemetry_kind,
        file_path=str(args.telemetry.resolve()),
        sync_tolerance_sec=0.1 if args.telemetry_kind == "srt" else 2.5,
        time_offset_sec=args.time_offset or 0.0,
    )
    names = [
        "ImageMotionEstimationNode",
        "GroundTrajectoryTrackerNode",
        "HomographyCalibrationNode",
        "MotionCompensationNode",
        "FlightGeoReferenceNode",
        "PostTrackingWorldProjectionNode",
        "TrackerInfoUpdateNode",
        "SpeedEstimationNode",
        "DirectionFlowNode",
        "LaneDetectionNode",
        "TrajectoryNode",
        "LaneChangeDetectionNode",
        "RoadMapMatchingNode",
        "EnforcementDetectionNode",
        "LaneAnalysisNode",
        "AutoLaneInferenceNode",
        "ConflictDetectionNode",
        "CalcStatisticsNode",
    ]
    nodes = [
        (name, getattr(importlib.import_module("nodes." + name), name)(cfg))
        for name in names
    ]
    reader = VideoReader(cfg["video_reader"], cfg["telemetry"])
    trace = DetectionTrace(
        args.trace,
        replay=True,
        identity={"video": str(args.video.resolve()), "stride": 3, "skip_secs": 0.0},
    )
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    totals = {name: 0.0 for name in names}
    start = time.perf_counter()

    def scalar(v):
        if isinstance(v, np.ndarray):
            return v.tolist()
        if isinstance(v, np.generic):
            return v.item()
        raise TypeError(type(v).__name__)

    with (args.out / "facts.jsonl").open("w") as stream:
        for i, frame in enumerate(reader.process()):
            if i >= args.frames or type(frame).__name__ == "VideoEndBreakElement":
                break
            trace.apply(frame)
            cv2.setRNGSeed(i)
            times = {}
            for name, node in nodes:
                t = time.perf_counter()
                frame = node.process(frame)
                times[name] = (time.perf_counter() - t) * 1000
                totals[name] += times[name]
            facts = {
                "frame_num": frame.frame_num,
                "ids": frame.id_list,
                "map": frame.track_id_by_association,
                "tracks": {
                    str(k): {
                        "class": v.vehicle_class,
                        "current_class": v.current_vehicle_class,
                        "speed": v.speed_kmh,
                        "avg_speed": v.avg_speed_kmh,
                        "max_speed": v.max_speed_kmh,
                        "points": v.trajectory_points,
                        "enu": v.trajectory_enu_m,
                        "times": v.trajectory_timestamps_sec,
                    }
                    for k, v in (frame.active_tracks or {}).items()
                },
                "events": frame.conflict_events,
                "lane_change": frame.lane_change_events,
                "info": frame.info,
                "completed": frame.completed_tracks,
            }
            for value in facts["tracks"].values():
                geometry = {key: value.pop(key) for key in ("points", "enu", "times")}
                value["source_point_count"] = len(geometry["points"])
                value["geometry_sha256"] = hashlib.sha256(
                    json.dumps(geometry, sort_keys=True, default=scalar).encode()
                ).hexdigest()
            stream.write(json.dumps(facts, sort_keys=True, default=scalar) + "\n")
            rows.append(
                {
                    "frame_num": frame.frame_num,
                    "times": times,
                    "tracks": len(frame.active_tracks or {}),
                    "geo": frame.geo_analytics_eligible,
                    "phase": frame.flight_phase,
                    "motion": getattr(frame, "motion_policy", None),
                    "schedule": getattr(frame, "analytics_schedule", None),
                }
            )
    trace.close()
    result = {
        "scope": "single-process fixed detection trace, no render/Kafka/DB; not end-to-end throughput",
        "app_root": str(root),
        "intervals": [state, speed, conflict],
        "motion": args.motion,
        "lane_change": args.lane_change,
        "frames": len(rows),
        "elapsed_sec": time.perf_counter() - start,
        "totals_ms": totals,
        "rows": rows,
        "facts_sha256": hashlib.sha256(
            (args.out / "facts.jsonl").read_bytes()
        ).hexdigest(),
    }
    (args.out / "result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}))


if __name__ == "__main__":
    main()
