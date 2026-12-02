"""Per-task analysis cadence. Observation recording is never scheduled away."""


class AnalyticsScheduler:
    def __init__(self, config):
        cfg = config.get("analytics_schedule", {})
        self.intervals = {}
        for name in ("state", "speed", "conflict"):
            value = cfg.get(name + "_interval_frames", 1)
            if type(value) is not int or value < 1:
                raise ValueError(name + "_interval_frames must be a positive integer")
            self.intervals[name] = value
        self.count = 0
        self.previous = None
        self.previous_ids = set()
        self.last_source_time = None
        self.max_gap = float(
            config.get("tracking_node", {}).get("max_frame_gap_sec", 0.5)
        )
        self.executions = dict.fromkeys(self.intervals, 0)
        self.forced = dict.fromkeys(self.intervals, 0)

    def apply(self, frame):
        self.count += 1
        signature = (
            frame.flight_phase,
            frame.geo_analytics_eligible,
            frame.tcc_analytics_eligible,
            (frame.tracking_diagnostics or {}).get("termination_reason"),
        )
        source_time = float(frame.timestamp)
        source_boundary = self.last_source_time is not None and (
            source_time <= self.last_source_time
            or source_time - self.last_source_time > self.max_gap
        )
        self.last_source_time = source_time
        boundary = (
            self.previous is None or signature != self.previous or source_boundary
        )
        self.previous = signature
        ids = set(frame.id_list or [])
        refresh_ids = ids - self.previous_ids
        self.previous_ids = ids
        due = {k: (self.count - 1) % n == 0 for k, n in self.intervals.items()}
        run = {k: value or boundary for k, value in due.items()}
        # A conflict evaluation may never consume stale class or motion facts.
        run["state"] |= run["conflict"]
        run["speed"] |= run["conflict"]
        for name in run:
            self.executions[name] += int(run[name])
            self.forced[name] += int(run[name] and not due[name])
        frame.analytics_schedule = {
            "processed_frame": self.count,
            "intervals": dict(self.intervals),
            "run": run,
            "boundary_refresh": boundary,
            "refresh_ids": sorted(refresh_ids),
            "executions": dict(self.executions),
            "forced": dict(self.forced),
        }


def analysis_due(frame, name):
    schedule = getattr(frame, "analytics_schedule", None)
    return schedule is None or schedule["run"][name]


def task_analysis_config(config):
    return {
        "egress_enabled": bool(config.get("pipeline", {}).get("egress_enabled", False)),
        "lane_change_enabled": bool(
            config.get("lane_change_detection", {}).get("enabled", True)
        ),
        "compensation_policy": config.get("flight_motion", {}).get(
            "compensation_policy", "always_visual"
        ),
        "analytics_schedule": dict(config.get("analytics_schedule", {})),
    }


def restore_task_analysis_config(config, *, restore_local_topology=False):
    """Read a mission's frozen settings before workers are started; never rewrite it."""
    import json
    import os
    from pathlib import Path

    mission = os.environ.get("MISSION_ID")
    if not mission or os.environ.get("TRAJECTORY_STORAGE_PROFILE") != "replay_v2":
        return
    if any(part in mission for part in ("/", "\\", "..")):
        raise ValueError("invalid mission identity")
    root = Path(
        os.environ.get(
            "TRAJECTORY_ARCHIVE_SPOOL_DIR",
            "/private/tmp/traffic-analyzer-replay-v2-spool",
        )
    )
    path = root / mission / "manifest.json"
    if not path.exists():
        return
    manifest = json.loads(path.read_text())
    frozen = manifest.get("analysis_features", {})
    if restore_local_topology:
        policy = manifest.get("sampling_policy")
        if policy is None:
            # Legacy unsampled archives precede the local four-worker default.
            config["pipeline"]["egress_enabled"] = False
            config["history_sampling"]["enabled"] = False
        else:
            config["history_sampling"] = dict(policy)
            if "egress_enabled" in frozen:
                config["pipeline"]["egress_enabled"] = frozen["egress_enabled"]
            elif not policy.get("enabled", True):
                # A v2 archive with uncompressed geometry used the egress worker.
                config["pipeline"]["egress_enabled"] = True
    config["lane_change_detection"]["enabled"] = frozen.get("lane_change_enabled", True)
    config["flight_motion"]["compensation_policy"] = frozen.get(
        "compensation_policy", "always_visual"
    )
    for name in ("state", "speed", "conflict"):
        key = name + "_interval_frames"
        config["analytics_schedule"][key] = frozen.get("analytics_schedule", {}).get(
            key, 1
        )
    AnalyticsScheduler(config)
