#!/usr/bin/env python3
"""Native real-entrypoint profiling, with owned outputs and no Kafka/DB writes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import uuid
import psutil


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--duration", type=float, default=360)
    p.add_argument("--workers", choices=[3, 4], type=int, default=3)
    p.add_argument("--state-interval", type=int, default=1)
    p.add_argument("--speed-interval", type=int, default=1)
    p.add_argument("--conflict-interval", type=int, default=1)
    p.add_argument("--lane-change", choices=["true", "false"], default="false")
    p.add_argument(
        "--motion", choices=["always_visual", "auto_hover_off"], default="always_visual"
    )
    p.add_argument("--video", type=Path)
    p.add_argument("--telemetry", type=Path)
    args = p.parse_args()
    if min(args.state_interval, args.speed_interval, args.conflict_interval) < 1:
        p.error("analysis intervals must be positive integers")
    root = Path(__file__).resolve().parents[1]
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    video = (
        args.video or next((root / "test_videos/inter_xqh").glob("*.mp4"))
    ).resolve()
    telemetry = (
        args.telemetry or root / "test_videos/inter_xqh/telemetry.srt"
    ).resolve()
    weight = root / "weights/yolo11s-visdrone.pt"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    identity = "pipe-mode-" + uuid.uuid4().hex[:8]
    env = os.environ.copy()
    for key in [
        "MISSION_ID",
        "SOURCE_PROFILE_ID",
        "TRAJECTORY_STORAGE_PROFILE",
        "RUNTIME_MAP_BUNDLE_JSON",
    ]:
        env.pop(key, None)
    env.update(
        VIDEO_SRC=str(video),
        FRAME_STRIDE="3",
        DETECTION_WEIGHT_PATH=str(weight),
        PIPELINE_EGRESS_ENABLED=str(args.workers == 4).lower(),
        PIPELINE_PERF_AUDIT="1",
        ROAD_FEATURES_ENABLED="true",
        LANE_CHANGE_DETECTION_ENABLED=args.lane_change,
        FLIGHT_COMPENSATION_POLICY=args.motion,
        ANALYTICS_STATE_INTERVAL_FRAMES=str(args.state_interval),
        ANALYTICS_SPEED_INTERVAL_FRAMES=str(args.speed_interval),
        ANALYTICS_CONFLICT_INTERVAL_FRAMES=str(args.conflict_interval),
        PIPELINE_ID=identity,
        CAMERA_ID="19004",
        TOPIC_NAME="uav_statistics",
        VIDEO_PORT=str(port),
        VIDEO_BIND_HOST="127.0.0.1",
        DATA_ROOT=str(out / "data"),
        KAFKA_SPOOL_DIR=str(out / "spool"),
        TRAJECTORY_ARCHIVE_SPOOL_DIR=str(out / "archive"),
        SURVEY_STORAGE_DIR=str(out / "survey"),
        PYTORCH_ENABLE_MPS_FALLBACK="1",
    )
    cmd = [
        sys.executable,
        str(root / "main_optimized.py"),
        f"hydra.run.dir={out}",
        f"pipeline.egress_enabled={args.workers == 4}",
        "pipeline.send_info_kafka=False",
        "pipeline.show_in_web=True",
        "pipeline.save_video=False",
        "show_node.imshow=False",
        "video_saver_node.save_conflict_clips=True",
        f"video_saver_node.out_folder={out}/evidence",
        "detection_node.device=mps",
        "detection_node.imgsz=960",
        "telemetry.enabled=True",
        "telemetry.source=srt",
        f"telemetry.file_path={telemetry}",
        f"geojson_export.output_dir={out}/geojson",
    ]
    manifest = {
        "scope": "native MPS, real rendering and evidence, Kafka OFF, no map bundle; not ingestion acceptance",
        "pipeline_id": identity,
        "workers": args.workers,
        "motion": args.motion,
        "lane_change": args.lane_change,
        "analytics_intervals": {
            "state": args.state_interval,
            "speed": args.speed_interval,
            "conflict": args.conflict_interval,
        },
        "command": cmd,
        "inputs": {str(f): digest(f) for f in [video, telemetry, weight]},
        "sources": {
            str(f.relative_to(root)): digest(f)
            for d in ["nodes", "elements", "services", "utils_local", "configs"]
            for f in (root / d).glob("*.py")
        },
        "requested_duration": args.duration,
    }
    manifest["sources"].update(
        {
            "main_optimized.py": digest(root / "main_optimized.py"),
            "configs/app_config.yaml": digest(root / "configs/app_config.yaml"),
        }
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    process = None
    seen = {}
    stop_reason = "duration"
    with (
        (out / "pipeline.log").open("w") as log,
        (out / "resources.jsonl").open("w") as resource,
    ):
        try:
            process = subprocess.Popen(
                cmd,
                cwd=root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            start = time.monotonic()
            print("START", identity, process.pid, flush=True)
            while process.poll() is None and time.monotonic() - start < args.duration:
                members = []
                try:
                    for child in [
                        psutil.Process(process.pid),
                        *psutil.Process(process.pid).children(recursive=True),
                    ]:
                        q = seen.setdefault(child.pid, child)
                        try:
                            members.append(
                                {
                                    "pid": q.pid,
                                    "cpu": q.cpu_percent(),
                                    "rss": q.memory_info().rss,
                                }
                            )
                        except psutil.Error:
                            pass
                except psutil.Error:
                    pass
                resource.write(
                    json.dumps(
                        {
                            "elapsed": time.monotonic() - start,
                            "system_cpu": psutil.cpu_percent(),
                            "available_memory": psutil.virtual_memory().available,
                            "free_disk": psutil.disk_usage(str(out)).free,
                            "processes": members,
                        }
                    )
                    + "\n"
                )
                resource.flush()
                if psutil.disk_usage(str(out)).free < 8 * 1024**3:
                    stop_reason = "disk_headroom"
                    break
                time.sleep(1)
            if process.poll() is not None:
                stop_reason = "natural_exit"
        finally:
            if process is not None and process.poll() is None:
                process.send_signal(signal.SIGTERM)
                try:
                    process.wait(timeout=150)
                except subprocess.TimeoutExpired:
                    stop_reason = "shutdown_timeout"
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
            if process is not None:
                manifest.update(
                    returncode=process.returncode,
                    elapsed_sec=time.monotonic() - start,
                    stop_reason=stop_reason,
                )
                (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in ["pipeline_id", "returncode", "elapsed_sec", "stop_reason"]
            }
        ),
        flush=True,
    )
    return (
        0
        if manifest["returncode"] == 0 and stop_reason in ["duration", "natural_exit"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
