"""Emit completed trajectory-only lane-change facts without lane geometry."""

from __future__ import annotations

import os
from collections import deque

from elements.FrameElement import FrameElement
from elements.VideoEndBreakElement import VideoEndBreakElement
from utils_local.lane_change import detect_lane_change
from utils_local.model_outputs import lane_transition
from utils_local.trajectory_lanes import TrajectoryLaneModel
from utils_local.track_lifecycle import mature_tracks_of
from utils_local.utils import profile_time


class LaneChangeDetectionNode:
    """A small pipeline adapter over the trajectory-shape detector."""

    def __init__(self, config: dict) -> None:
        cfg = config.get("lane_change_detection", {})
        self.enabled = bool(cfg.get("enabled", True))
        self.stable_window_sec = float(cfg.get("stable_window_sec", 2.0))
        self.min_lateral_speed_mps = float(cfg.get("min_lateral_speed_mps", 0.2))
        self.min_lateral_displacement_m = float(cfg.get("min_lateral_displacement_m", 2.0))
        self.min_lateral_displacement_px = float(cfg.get("min_lateral_displacement_px", 12.0))
        self.max_heading_change_deg = float(cfg.get("max_heading_change_deg", 20.0))
        lane_config = dict(config.get("trajectory_lane_inference") or {})
        if not self.enabled:
            lane_config["enabled"] = False
        self.lane_model = TrajectoryLaneModel(lane_config,
            scope=(os.environ.get("PIPELINE_ID") or os.environ.get("MISSION_ID") or "pipeline") + ":online")
        lane_cfg = config.get("trajectory_lane_inference", {})
        self.history_sec = float(lane_cfg.get("history_window_sec", 20.0))
        self.history_limit = int(lane_cfg.get("max_history_points", 512))
        self.max_observation_gap = float(lane_cfg.get("max_observation_gap_sec", 2.0))
        if self.history_sec <= 2 * self.stable_window_sec or not 16 <= self.history_limit <= 4096 or self.max_observation_gap <= 0:
            raise ValueError("invalid lane change history bounds")
        self._histories = {}
        self._history_refs = {}
        self._emitted_end_by_track: dict[int, float] = {}

    def _observations(self, track, frame_element: FrameElement):
        enu = list(getattr(track, "position_history_enu_m", None) or [])
        pixels = list(getattr(track, "position_history", None) or [])
        if enu and abs(float(enu[-1][2]) - float(frame_element.timestamp)) <= .001:
            incoming, basis = enu, "trajectory_only_enu"
            displacement, speed = self.min_lateral_displacement_m, self.min_lateral_speed_mps
        elif (pixels and abs(float(pixels[-1][2]) - float(frame_element.timestamp)) <= .001
              and bool(getattr(frame_element, "is_hovering", False))):
            incoming, basis = pixels, "trajectory_only_hover_pixels"
            displacement, speed = self.min_lateral_displacement_px, self.min_lateral_speed_mps
        else:
            self._histories.pop(track.id, None)
            self._history_refs.pop(track.id, None)
            return None
        old_basis, history = self._histories.get(track.id, (basis, deque(maxlen=self.history_limit)))
        if history and incoming[-1][2] < history[-1][2]:
            history = deque(maxlen=self.history_limit)
            self._emitted_end_by_track.pop(int(track.id), None)
        reference = getattr(frame_element, "flight_segment_id", None) if basis == "trajectory_only_hover_pixels" else "mission_enu"
        if old_basis != basis or self._history_refs.get(track.id, reference) != reference:
            history = deque(maxlen=self.history_limit)
        self._history_refs[track.id] = reference
        for point in incoming:
            if history and point[2] <= history[-1][2]:
                continue
            if history and point[2] - history[-1][2] > self.max_observation_gap:
                history.clear()
            history.append(tuple(point))
        if history:
            cutoff = history[-1][2] - self.history_sec
            while history and history[0][2] < cutoff:
                history.popleft()
        self._histories[track.id] = basis, history
        return (list(history), basis, displacement, speed) if len(history) >= 7 else None

    @profile_time
    def process(self, frame_element: FrameElement) -> FrameElement:
        if isinstance(frame_element, VideoEndBreakElement):
            self._histories.clear()
            self._history_refs.clear()
            self._emitted_end_by_track.clear()
            return frame_element
        frame_element.lane_change_events = []
        frame_element.lane_change_diagnostics = {"enabled": self.enabled, "status": "evaluated" if self.enabled else "disabled_by_config"}
        if not self.enabled:
            return frame_element
        tracks = mature_tracks_of(frame_element)
        for key in (set(self._histories) | set(self._history_refs) | set(self._emitted_end_by_track)) - set(tracks):
            self._histories.pop(key, None)
            self._history_refs.pop(key, None)
            self._emitted_end_by_track.pop(int(key), None)
        for track_id, track in tracks.items():
            observed_at = getattr(track, "current_observation_timestamp_sec", None)
            if observed_at is not None and abs(float(observed_at) - float(frame_element.timestamp)) > .001:
                continue
            candidate = self._observations(track, frame_element)
            if candidate is None:
                continue
            observations, basis, min_displacement, min_speed = candidate
            last_end = self._emitted_end_by_track.get(int(track_id))
            if last_end is not None:
                observations = [point for point in observations if float(point[2]) > last_end]
            fact = detect_lane_change(
                observations,
                min_lateral_displacement=min_displacement,
                stable_window_sec=self.stable_window_sec,
                min_lateral_speed=min_speed,
                max_heading_change_deg=self.max_heading_change_deg,
            )
            if fact is None:
                continue
            if self.lane_model.enabled:
                fact.update(self.lane_model.infer(observations, fact,
                    space="ENU" if basis == "trajectory_only_enu" else "hover_pixels", support=str(track_id),
                    reference=getattr(frame_element, "flight_segment_id", None)))
            else:
                fact.update(lane_transition(fact, [
                    {"lane_id": lane, "timestamp": timestamp, "quality": getattr(track, "road_match_quality", "missing")}
                    for lane, timestamp in getattr(track, "lane_history", [])
                ]))
            fact.update({
                "event_id": f"lane-change:{track_id}:{int(fact['start_time_sec'] * 1000)}",
                "track_id": track_id,
                "inference_basis": basis,
                "quality_status": "unverified",
            })
            self._emitted_end_by_track[int(track_id)] = fact["end_time_sec"]
            frame_element.lane_change_events.append(fact)
        return frame_element
