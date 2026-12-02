"""KafkaProducerNode — 异步发送 + 遥测发布 + 动态道路数 + 多因子拥堵指数

改进点（审查报告 T-101 / T-103 / T-201 / T-203）:
  T-101: 独立发送线程 + 有界队列，Kafka 不可用时不阻塞管道
  T-103: 新增 uav_telemetry_{N} topic，5Hz 节流发布遥测数据
  T-201: roads_activity 改为动态数组 [{"id": 1, "activity": 4.2}, ...]
  T-203: congestion_index 改为多因子计算 (车辆密度 + 排队 + 低速比例)
"""

from utils_local.analytics_schedule import task_analysis_config
import base64
import logging
import math
import os
import re
import time
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from json import dumps

import cv2
from kafka import KafkaProducer
from utils_local.kafka_security import kafka_security_options

from elements.FrameElement import FrameElement
from elements.VideoEndBreakElement import VideoEndBreakElement
from nodes.ReliableKafkaPublisher import ReliableKafkaPublisher, kafka_compression_type
from services.MissionTrajectoryArchive import MissionTrajectoryArchive
from utils_local.coordinates import enu_to_gcj02, normalize_telemetry_position
from utils_local.replay_topics import build_replay_v2_topics
from utils_local.runtime_logging import stage
from utils_local.track_lifecycle import active_tracks_of, mature_tracks_of
from utils_local.utils import profile_time

logger = logging.getLogger(__name__)


def is_business_tcc_event(event: dict) -> bool:
    """Return whether an event belongs to the canonical path-intersection TCC count."""
    prediction_type = event.get("prediction_type")
    distance_m = event.get("distance_m")
    try:
        at_path_intersection = abs(float(distance_m)) <= 0.01
    except (TypeError, ValueError):
        at_path_intersection = False
    return at_path_intersection and prediction_type in {None, "path_intersection"}


class KafkaProducerNode:
    def __init__(self, config) -> None:
        config_kafka = config["kafka_producer_node"]
        bootstrap_servers = config_kafka["bootstrap_servers"]
        self.camera_id = config_kafka["camera_id"]
        self.drone_id = (
            config_kafka.get("drone_id")
            or os.environ.get("DRONE_ID")
            or f"drone_{self.camera_id}"
        )
        self.storage_profile = os.environ.get("TRAJECTORY_STORAGE_PROFILE", "live")
        self.source_profile_id = os.environ.get("SOURCE_PROFILE_ID")
        (
            self.topic_name,
            self.track_complete_topic,
            self.conflicts_topic,
            self.telemetry_topic,
            self.mission_topic,
        ) = self._topics_for_profile(
            self.storage_profile,
            self.source_profile_id,
            self.camera_id,
        )
        self.enforcement_topic = self._enforcement_topic_for_profile(
            self.storage_profile, self.source_profile_id, self.camera_id
        )
        self.how_often_sec = config_kafka["how_often_sec"]
        self.last_send_time = None
        from utils_local.kafka_topic_preflight import check_fixed_topics
        check_fixed_topics(bootstrap_servers, kafka_security_options())
        self.kafka_producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            **kafka_security_options(),
            value_serializer=lambda x: dumps(x, separators=(",", ":")).encode("utf-8"),
            # 增加重试和超时配置以提高可靠性
            retries=3,
            request_timeout_ms=5000,
            compression_type=kafka_compression_type(self.storage_profile),
        )

        self.mission_id = os.environ.get("MISSION_ID")
        self.pipeline_id = os.environ.get("PIPELINE_ID")
        self.run_id = os.environ.get("RUN_ID") or self.pipeline_id
        self.inter_id = os.environ.get("INTER_ID") or os.environ.get("INTERSECTION_ID")
        self.road_data_version = os.environ.get("ROAD_DATA_VERSION")
        self.road_context_status = os.environ.get("ROAD_CONTEXT_STATUS", "missing")
        self.quality_status = os.environ.get("QUALITY_STATUS", "unverified")
        spool_dir = os.environ.get("KAFKA_SPOOL_DIR", "output/kafka-spool")
        spool_name = re.sub(
            r"[^A-Za-z0-9_.-]", "_", self.pipeline_id or f"camera-{self.camera_id}"
        )
        self.publisher = ReliableKafkaPublisher(
            self.kafka_producer,
            os.path.join(spool_dir, spool_name),
            queue_size=int(config_kafka.get("send_queue_size", 200)),
        )
        self.shutdown_drain_timeout_sec = float(
            config_kafka.get("shutdown_drain_timeout_sec", 120.0)
        )
        self.trajectory_archive = None
        self._last_replay_frame = None
        self._replay_source_start_sec = None
        self._replay_start_published = False
        if self.storage_profile == "replay_v2":
            if not self.mission_id:
                raise ValueError(
                    "MISSION_ID is required for replay_v2 trajectory archive"
                )
            archive_root = os.environ.get(
                "TRAJECTORY_ARCHIVE_SPOOL_DIR",
                "/private/tmp/traffic-analyzer-replay-v2-spool",
            )
            detector_config = config.get("detection_node", {})
            self.trajectory_archive = MissionTrajectoryArchive(
                archive_root,
                lane_inference_config=dict(config.get("trajectory_lane_inference", {})),
                lane_change_enabled=bool(config.get("lane_change_detection", {}).get("enabled", True)),
                analysis_config=task_analysis_config(config),
                sampling_policy=(
                    {
                        **dict(config.get("history_sampling", {})),
                        "enabled": bool(
                            config.get("history_sampling", {}).get(
                                "enabled",
                                os.environ.get(
                                    "HISTORY_SAMPLING_ENABLED", "false"
                                ).lower()
                                == "true",
                            )
                        ),
                    }
                    if bool(config.get("pipeline", {}).get("egress_enabled", False))
                    or os.environ.get("HISTORY_SAMPLING_ENABLED", "false").lower()
                    == "true"
                    else None
                ),
                appearance_model_path=(
                    os.environ.get("REPLAY_V2_APPEARANCE_MODEL_PATH")
                    or detector_config.get("weight_pth")
                ),
            )

        if self.trajectory_archive is not None:
            from services.IncrementalTrajectoryArchive import relation_worker
            relation_worker(self).start()

        self.buffer_analytics_sec = (
            config["general"]["buffer_analytics"] * 60
            + config["general"]["min_time_life_track"]
        )  # 这是缓冲区积累的时间，过早输出统计信息还为时过早

        # ── FPS 计算（基于wall-clock滑动窗口）──
        self._fps_window_sec = 2.0
        self._fps_timestamps = []

        # intersection_id: use INTERSECTION_ID env var if set (from PipelineManager),
        # otherwise derive from camera_id (legacy mode for Docker camera containers)
        env_intersection_id = os.environ.get("INTERSECTION_ID")
        if env_intersection_id:
            self.intersection_id = env_intersection_id
        else:
            self.intersection_id = f"INT_camera_{self.camera_id}"

        # ── T-103: 遥测发布 ──
        self._telemetry_interval = 0.2  # 5Hz 节流
        self._last_telemetry_time = 0.0

        # ── T-203: 拥堵指数参数 ──
        # 路口设计通行能力（辆/分钟），用于归一化车辆密度因子
        # 可从配置覆盖，默认 30 veh/min（典型四向路口）
        self._capacity_veh_per_min = config.get("kafka_producer_node", {}).get(
            "capacity_veh_per_min", 30.0
        )
        # 排队长度阈值（米），超过视为严重排队
        self._queue_threshold_m = config.get("kafka_producer_node", {}).get(
            "queue_threshold_m", 80.0
        )
        # 自由流速度（km/h），用于计算低速因子
        self._free_flow_speed_kmh = config.get("kafka_producer_node", {}).get(
            "free_flow_speed_kmh", 40.0
        )
        self._snapshot_width = config.get("kafka_producer_node", {}).get(
            "annotation_snapshot_width", 960
        )
        self._snapshot_jpeg_quality = config.get("kafka_producer_node", {}).get(
            "annotation_snapshot_jpeg_quality", 75
        )
        self._hover_annotation_snapshot_enabled = bool(
            config.get("kafka_producer_node", {}).get(
                "hover_annotation_snapshot_enabled", True
            )
        )
        self._active_trajectory_tail_points = int(
            config.get("kafka_producer_node", {}).get(
                "active_trajectory_tail_points", 30
            )
        )
        self._realtime_trajectory_max_tracks = max(
            1,
            int(
                config.get("kafka_producer_node", {}).get(
                    "realtime_trajectory_max_tracks", 200
                )
            ),
        )
        self._event_snapshot_congestion_threshold = float(
            config.get("kafka_producer_node", {}).get(
                "event_snapshot_congestion_threshold", 4.0
            )
        )
        self._event_snapshot_consecutive_samples = int(
            config.get("kafka_producer_node", {}).get(
                "event_snapshot_consecutive_samples", 30
            )
        )
        self._congestion_snapshot_count = 0

    @staticmethod
    def _canonical_topics(camera_id) -> tuple[str, str, str, str]:
        """Build the frozen camera-scoped Topic set without string derivation."""
        value = str(camera_id)
        if not value or len(value) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("camera_id contains unsupported Topic characters")
        return (
            "uav_statistics",
            "uav_track_complete",
            "uav_conflicts",
            "uav_telemetry",
        )

    @staticmethod
    def _topics_for_profile(
        storage_profile: str,
        source_profile_id: str | None,
        camera_id,
    ) -> tuple[str, str, str, str, str | None]:
        if storage_profile == "replay_v2":
            if not source_profile_id:
                raise ValueError(
                    "SOURCE_PROFILE_ID is required for replay_v2 Kafka Topics"
                )
            topics = build_replay_v2_topics(source_profile_id)
            return (
                topics.statistics,
                topics.track_complete,
                topics.conflicts,
                topics.telemetry,
                topics.mission,
            )
        canonical = KafkaProducerNode._canonical_topics(camera_id)
        return (*canonical, None)

    @staticmethod
    def _enforcement_topic_for_profile(
        storage_profile: str, source_profile_id: str | None, camera_id
    ) -> str:
        if storage_profile == "replay_v2":
            if not source_profile_id:
                raise ValueError(
                    "SOURCE_PROFILE_ID is required for replay_v2 enforcement Topic"
                )
            return "uav_enforcement_clues"
        value = str(camera_id)
        if not value or len(value) > 64 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("camera_id contains unsupported Topic characters")
        return "uav_enforcement_clues"

    def _canonical_envelope(
        self,
        msg_type: str,
        data: dict,
        frame_element: FrameElement,
        *,
        message_id: str | None = None,
    ) -> dict:
        """Wrap business data in the ADR-019 v1 message envelope."""
        produced_at = datetime.now(UTC)
        telemetry = getattr(frame_element, "telemetry", None) or {}
        recording_clock = getattr(self, "_recording_clock", None)
        if recording_clock is None:
            import json

            self._recording_clock = recording_clock = json.loads(
                os.environ.get("RECORDING_CLOCK_JSON") or "{}"
            )
        recording_origin = recording_clock.get("capture_origin_utc")
        media_sec = float(frame_element.timestamp) if recording_origin else None
        if recording_origin and msg_type == "uav_track_complete":
            seconds = data.get("trajectory_timestamps_sec") or []
            if not seconds and data.get("points"):
                seconds = [point["source_timestamp_sec"] for point in (data["points"][0], data["points"][-1])]
            if seconds:
                first_sec, media_sec = float(seconds[0]), float(seconds[-1])
                data = {
                    **data,
                    "started_at": (
                        datetime.fromisoformat(recording_origin) + timedelta(seconds=first_sec)
                    ).isoformat(),
                    "duration_sec": media_sec - first_sec,
                }
        recorded_at = (
            (datetime.fromisoformat(recording_origin) + timedelta(seconds=media_sec)).isoformat()
            if recording_origin else telemetry.get("recorded_at")
        )
        occurred_at = recorded_at or produced_at.isoformat()
        if recorded_at and getattr(frame_element, "source_is_realtime", False):
            semantics = "event_time"
            time_quality = "verified"
        elif recorded_at:
            semantics = "reconstructed"
            time_quality = "reconstructed"
        else:
            semantics = "consumer_time"
            time_quality = "ingest_only"
        frame_quality = getattr(frame_element, "geo_reference_quality", None)
        dynamic_quality = (
            frame_quality.get("status")
            if isinstance(frame_quality, dict)
            else getattr(self, "quality_status", "unverified")
        )
        payload_quality = data.get("tracking_quality")
        if isinstance(payload_quality, str) and payload_quality in {
            "degraded",
            "unverified",
        }:
            dynamic_quality = payload_quality
        elif isinstance(payload_quality, dict) and any(
            value in {"degraded", "unverified"} for value in payload_quality.values()
        ):
            dynamic_quality = "degraded"
        if msg_type == "uav_conflict":
            if time_quality in {"ingest_only", "quarantined"}:
                dynamic_quality = "unverified"
            elif time_quality == "inferred" and dynamic_quality == "verified":
                dynamic_quality = "degraded"
        if msg_type == "uav_enforcement_clue":
            clue_quality = data.get("quality_status", "unverified")
            if dynamic_quality != "degraded" or clue_quality != "unverified":
                dynamic_quality = clue_quality
        envelope_data = {
            "mission_id": getattr(self, "mission_id", None),
            "pipeline_id": getattr(self, "pipeline_id", None),
            "run_id": getattr(self, "run_id", None),
            "source_profile_id": getattr(self, "source_profile_id", None),
            **data,
        }
        if recording_origin:
            envelope_data["recording_capture_time_source"] = recording_clock["time_source"]
            source_event_id = envelope_data.get("source_event_id")
            if msg_type == "uav_enforcement_clue" and source_event_id:
                identity = f"uav-enforcement:{envelope_data['mission_id']}:{source_event_id}"
                envelope_data["source_event_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, identity))
        if getattr(self, "storage_profile", "live") == "replay_v2":
            source_start = getattr(self, "_replay_source_start_sec", None)
            try:
                source_timestamp = media_sec if recording_origin else float(frame_element.timestamp)
                source_start = float(source_start)
            except (TypeError, ValueError) as exc:
                raise RuntimeError(
                    "replay_v2 source start must be registered before publishing"
                ) from exc
            if not math.isfinite(source_timestamp) or not math.isfinite(source_start):
                raise RuntimeError("replay_v2 source timestamps must be finite")
            offset_ms = round((source_timestamp - source_start) * 1000)
            if offset_ms < 0:
                raise RuntimeError("replay_v2 source timestamp precedes Mission start")
            envelope_data["offset_ms"] = offset_ms
            basis = getattr(self, '_replay_time_basis', None)
            if recording_origin:
                basis = datetime.fromisoformat(recording_origin) + timedelta(seconds=source_start)
                envelope_data["mission_capture_started_at"] = basis.isoformat()
                self._replay_time_basis = basis
            elif basis is None:
                basis = datetime.fromisoformat(str(occurred_at).replace('Z', '+00:00')) - timedelta(milliseconds=offset_ms)
                self._replay_time_basis = basis
            occurred_at = (basis + timedelta(milliseconds=offset_ms)).isoformat()

        return {
            "message_id": message_id or str(uuid.uuid4()),
            "msg_type": msg_type,
            "schema_version": f"{msg_type}/v1",
            "transport_version": "uav-fixed/v2",
            "storage_profile": getattr(self, "storage_profile", "live"),
            "deployment_id": os.environ.get("DEPLOYMENT_ID", "local"),
            "occurred_at": occurred_at,
            "produced_at": produced_at.isoformat(),
            "source_system": "uav_traffic_analyzer_ai",
            "camera_id": f"id_{self.camera_id}",
            "drone_id": getattr(self, "drone_id", f"drone_{self.camera_id}"),
            "intersection_id": self.intersection_id,
            "inter_id": getattr(self, "inter_id", self.intersection_id),
            "road_data_version": getattr(self, "road_data_version", None),
            "road_context_status": getattr(self, "road_context_status", "missing"),
            "trace_id": str(uuid.uuid4()),
            "source_time_raw": {
                "frame_timestamp_sec": media_sec if recording_origin else frame_element.timestamp,
                **({"capture_time_source": recording_clock["time_source"]} if recording_origin else {}),
            },
            "source_time_semantics": semantics,
            "time_quality": time_quality,
            "quality_status": dynamic_quality,
            "data": envelope_data,
        }

    def _enqueue(self, topic: str, data: dict, *, durable: bool = False):
        from utils_local.track_message_codec import transport_messages
        archive = getattr(self, 'trajectory_archive', None)
        if archive is not None:
            from services.MissionTrajectoryArchive import _atomic_json
            marker = archive.spool_root / 'fixed-topics-v2.active'
            if not marker.exists():
                _atomic_json(marker, {'transport_version': 'uav-fixed/v2'})
        for message in transport_messages(data):
            self.publisher.publish(topic, message, durable=durable)

    def _delivery_snapshot(self) -> dict:
        publisher = getattr(self, "publisher", None)
        if publisher is None:
            return {
                "expected_samples": 0,
                "actual_samples": 0,
                "dropped_samples": 0,
                "coverage_ratio": 1.0,
                "drop_reason": None,
                "durable_pending": 0,
            }
        return publisher.snapshot()

    def _compute_fps(self) -> float:
        """基于wall-clock滑动窗口计算实时FPS。"""
        now = time.monotonic()
        self._fps_timestamps.append(now)
        cutoff = now - self._fps_window_sec
        # Keep one interval across the cutoff, including when a frame takes >2s.
        while len(self._fps_timestamps) > 2 and self._fps_timestamps[1] <= cutoff:
            self._fps_timestamps.pop(0)
        if len(self._fps_timestamps) >= 2:
            dt = self._fps_timestamps[-1] - self._fps_timestamps[0]
            if dt > 0:
                return round((len(self._fps_timestamps) - 1) / dt, 3)
        return 0.0

    @staticmethod
    def _recognition_diagnostics(frame_element: FrameElement) -> dict:
        """Expose detector-to-current-track coverage without claiming truth accuracy."""
        small_target_max_area_px2 = 4096

        def small_target_counts(boxes, classes) -> tuple[int, dict[str, int]]:
            counts: Counter[str] = Counter()
            for box, class_name in zip(boxes or [], classes):
                if not isinstance(box, (list, tuple)) or len(box) < 4:
                    continue
                width = max(float(box[2]) - float(box[0]), 0.0)
                height = max(float(box[3]) - float(box[1]), 0.0)
                if (
                    width > 0
                    and height > 0
                    and width * height <= small_target_max_area_px2
                ):
                    counts[str(class_name)] += 1
            return sum(counts.values()), dict(sorted(counts.items()))

        detection_quality = getattr(frame_element, "detection_diagnostics", None) or {}
        detected_classes = [
            str(value) for value in (getattr(frame_element, "detected_cls", None) or [])
        ]
        tracked_classes = [
            str(value) for value in (getattr(frame_element, "tracked_cls", None) or [])
        ]
        valid_detections = int(
            detection_quality.get(
                "valid_detection_count",
                len(getattr(frame_element, "detected_xyxy", None) or []),
            )
        )
        emitted_tracks = len(getattr(frame_element, "id_list", None) or [])
        small_detections, small_detection_classes = small_target_counts(
            getattr(frame_element, "detected_xyxy", None), detected_classes
        )
        small_tracks, small_track_classes = small_target_counts(
            getattr(frame_element, "tracked_xyxy", None), tracked_classes
        )
        return {
            "truth_status": "not_evaluated",
            "truth_reason": "approved_external_truth_unavailable",
            "valid_yolo_detection_count": valid_detections,
            "yolo_class_counts": dict(sorted(Counter(detected_classes).items())),
            "emitted_image_track_count": emitted_tracks,
            "emitted_track_class_counts": dict(
                sorted(Counter(tracked_classes).items())
            ),
            "unassociated_detection_count": max(valid_detections - emitted_tracks, 0),
            "same_frame_track_to_detection_ratio": round(
                emitted_tracks / valid_detections, 4
            )
            if valid_detections
            else None,
            "invalid_detector_geometry_count": int(
                detection_quality.get("invalid_geometry_count", 0)
            ),
            "small_target_max_area_px2": small_target_max_area_px2,
            "small_yolo_detection_count": small_detections,
            "small_emitted_track_count": small_tracks,
            "small_track_to_detection_ratio": round(small_tracks / small_detections, 4)
            if small_detections
            else None,
            "small_yolo_class_counts": small_detection_classes,
            "small_emitted_track_class_counts": small_track_classes,
        }

    def _compute_congestion_index(
        self, cars: int, roads_activity: dict, frame_element: FrameElement
    ) -> float:
        """多因子拥堵指数 (0-10)。

        因子1: 车辆密度 (0-4分) — 当前车辆数 / 路口通行能力
        因子2: 排队严重度 (0-3分) — 最大排队长度 / 阈值
        因子3: 低速比例 (0-3分) — 排队车辆占比
        """
        # 因子1: 车辆密度 (0-4)
        density = cars / max(self._capacity_veh_per_min, 1)
        vehicle_score = min(density, 1.0) * 4

        # 因子2: 排队严重度 (0-3) — 从 direction_stats 或 lane_stats 获取排队长度
        max_queue_m = 0.0
        direction_stats = getattr(frame_element, "direction_stats", None)
        if direction_stats:
            for d_key in ("straight", "left_turn", "right_turn", "u_turn"):
                d = direction_stats.get(d_key, {})
                q = d.get("queue_length_m", 0)
                max_queue_m = max(max_queue_m, q)
        lane_stats = getattr(frame_element, "lane_stats", None)
        if lane_stats:
            for lv in lane_stats.values():
                q = lv.get("queue_length_m", 0) if isinstance(lv, dict) else 0
                max_queue_m = max(max_queue_m, q)
        queue_score = min(max_queue_m / max(self._queue_threshold_m, 1), 1.0) * 3

        # 因子3: 低速比例 (0-3) — 只统计成熟业务轨迹
        slow_count = 0
        total_tracks = 0
        for track in mature_tracks_of(frame_element).values():
            total_tracks += 1
            if track.avg_speed_kmh is not None and track.avg_speed_kmh < 10:
                slow_count += 1
        slow_ratio = slow_count / max(total_tracks, 1)
        speed_score = slow_ratio * 3

        return round(vehicle_score + queue_score + speed_score, 1)

    def _encode_annotation_snapshot(self, frame_element: FrameElement) -> dict | None:
        """Return a compact JPEG snapshot for hover-created annotation tasks."""
        reference = getattr(frame_element, "annotation_snapshot", None)
        if reference:
            from pathlib import Path
            import hashlib

            root = Path(
                os.environ.get("SURVEY_STORAGE_DIR", ".runtime/survey")
            ).resolve()
            path = (root / reference["storage_key"]).resolve()
            if not path.is_relative_to(root):
                raise ValueError("unsafe annotation evidence path")
            content = path.read_bytes()
            if (
                len(content) != reference["size_bytes"]
                or hashlib.sha256(content).hexdigest() != reference["sha256"]
            ):
                raise ValueError("annotation snapshot hash mismatch")
            return {
                "annotation_snapshot_jpeg": base64.b64encode(content).decode("ascii"),
                "annotation_snapshot_width": reference["width"],
                "annotation_snapshot_height": reference["height"],
            }
        frame = getattr(frame_element, "frame_result", None)
        if frame is None:
            frame = getattr(frame_element, "frame", None)
        if frame is None:
            return None

        height, width = frame.shape[:2]
        out_frame = frame
        snapshot_width = int(getattr(self, "_snapshot_width", 960))
        jpeg_quality = int(getattr(self, "_snapshot_jpeg_quality", 75))
        if width > snapshot_width:
            scale = snapshot_width / width
            out_frame = cv2.resize(
                frame,
                (snapshot_width, int(height * scale)),
                interpolation=cv2.INTER_AREA,
            )

        ok, buf = cv2.imencode(
            ".jpg",
            out_frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality],
        )
        if not ok:
            return None

        out_height, out_width = out_frame.shape[:2]
        return {
            "annotation_snapshot_jpeg": base64.b64encode(buf).decode("ascii"),
            "annotation_snapshot_width": out_width,
            "annotation_snapshot_height": out_height,
        }

    def _needs_hover_annotation_snapshot(self, frame_element: FrameElement) -> bool:
        """Return whether this hover frame still needs a lane-annotation image.

        A complete Runtime Road Map Bundle already contains the published
        lane-verified map. Re-sending a base64 JPEG on every hover stats sample
        is redundant and can push the canonical realtime record over Kafka's
        request-size limit.
        """
        if not getattr(self, "_hover_annotation_snapshot_enabled", True):
            return False
        if not getattr(frame_element, "is_hovering", False):
            return False
        frame_status = getattr(frame_element, "road_context_status", None)
        pipeline_status = getattr(self, "road_context_status", "missing")
        return "complete" not in {frame_status, pipeline_status}

    def _build_active_trajectories(self, frame_element: FrameElement) -> list[dict]:
        """Serialize active track trajectories for real-time BEV rendering.

        Completed tracks are still published on uav_track_complete_*; this snapshot
        lets the platform draw in-progress trajectories at the same cadence as
        the left-side detection stream.
        """
        mature_tracks = mature_tracks_of(frame_element)
        if not mature_tracks:
            return []

        anchor_gcj02 = getattr(frame_element, "anchor_gcj02", None)

        active = []
        for track_id, track in sorted(mature_tracks.items(), key=lambda item: item[0]):
            bbox_center_px = getattr(track, "trajectory_points", None) or []
            ground_contact_px = getattr(track, "ground_contact_points_px", None) or []
            trajectory_px = (
                ground_contact_px
                if len(ground_contact_px) == len(bbox_center_px) and ground_contact_px
                else bbox_center_px
            )
            if not trajectory_px:
                continue

            tail_points = max(getattr(self, "_active_trajectory_tail_points", 30), 1)
            local_count = len(trajectory_px)
            total_points = int(getattr(track, "trajectory_point_count", local_count))
            tail_start = max(local_count - tail_points, 0)
            absolute_tail_start = max(total_points - tail_points, 0)
            trajectory_tail_px = trajectory_px[tail_start:]

            px_points = [
                [round(float(x), 2), round(float(y), 2)] for x, y in trajectory_tail_px
            ]
            item = {
                "track_id": track.id,
                "vehicle_class": track.vehicle_class,
                "yolo_class_id": track.yolo_class_id,
                "yolo_class_name": track.yolo_class_name,
                "yolo_model_id": track.yolo_model_id,
                "class_mapping_version": track.class_mapping_version,
                "direction_class": track.direction_class,
                "turn_behavior": track.turn_behavior,
                "duration_sec": round(track.timestamp_last - track.timestamp_first, 2),
                "avg_speed_kmh": (
                    round(track.avg_speed_kmh, 1)
                    if track.avg_speed_kmh is not None
                    else None
                ),
                **({"speed_computed_at": track.speed_computed_at,
                    "speed_is_current": track.speed_computed_at == float(frame_element.timestamp)}
                   if getattr(track, "speed_computed_at", None) is not None else {}),
                "max_speed_kmh": (
                    round(track.max_speed_kmh, 1)
                    if track.max_speed_kmh is not None
                    else None
                ),
                "trajectory_px": px_points,
                "trajectory_point_count": total_points,
                "trajectory_tail_start": absolute_tail_start,
                "is_trajectory_tail": absolute_tail_start > 0,
                "timestamp_first": track.timestamp_first,
                "timestamp_last": track.timestamp_last,
                "trajectory_output_eligible": True,
                "geo_analytics_eligible": bool(
                    getattr(track, "geo_analytics_eligible", False)
                ),
                "road_analytics_eligible": bool(
                    getattr(track, "road_analytics_eligible", False)
                ),
                "tcc_analytics_eligible": bool(
                    getattr(track, "tcc_analytics_eligible", False)
                ),
                "formal_analytics_eligible": bool(
                    getattr(track, "road_analytics_eligible", False)
                ),
                "road_context_status": getattr(track, "road_context_status", "missing"),
                "quality_status": (
                    "verified"
                    if getattr(track, "road_analytics_eligible", False)
                    else "degraded"
                ),
                "quality_reasons": list(getattr(track, "quality_reasons", None) or []),
            }
            if getattr(track, "association_id", None) is not None:
                item["association_id"] = int(track.association_id)
            if len(ground_contact_px) == len(bbox_center_px) and ground_contact_px:
                item["trajectory_bbox_center_px"] = [
                    [round(float(x), 2), round(float(y), 2)]
                    for x, y in bbox_center_px[tail_start:]
                ]
            timestamps = getattr(track, "trajectory_timestamps_sec", None) or []
            if len(timestamps) == local_count:
                item["trajectory_timestamps_sec"] = [
                    round(float(value), 3) for value in timestamps[tail_start:]
                ]
            frame_nums = getattr(track, "trajectory_frame_nums", None) or []
            if len(frame_nums) == local_count:
                item["trajectory_frame_nums"] = [
                    int(value) for value in frame_nums[tail_start:]
                ]

            trajectory_enu = getattr(track, "trajectory_enu_m", None) or []
            # Every ENU point was resolved with the projection of its own source
            # frame in TrackerInfoUpdateNode.  Reprojecting trajectory_px with the
            # latest frame H corrupts history whenever the UAV is moving.
            if len(trajectory_enu) == local_count:
                pts_world = trajectory_enu[tail_start:]
                world_points = [
                    [round(float(point[0]), 2), round(float(point[1]), 2)]
                    if point is not None
                    else None
                    for point in pts_world
                ]
                item["trajectory_enu_m"] = world_points
                valid_world_points = [
                    point for point in world_points if point is not None
                ]
                if valid_world_points:
                    item["current_point_enu_m"] = valid_world_points[-1]
                if anchor_gcj02:
                    item["anchor_gcj02"] = [
                        round(anchor_gcj02[0], 6),
                        round(anchor_gcj02[1], 6),
                    ]
                    stored_gcj02 = getattr(track, "trajectory_gcj02", None) or []
                    if len(stored_gcj02) == local_count:
                        gcj02_tail = stored_gcj02[tail_start:]
                    else:
                        gcj02_tail = [
                            (
                                enu_to_gcj02(point[0], point[1], anchor_gcj02)
                                if point is not None
                                else None
                            )
                            for point in world_points
                        ]
                    item["trajectory_gcj02"] = [
                        [round(point[0], 8), round(point[1], 8)]
                        if point is not None
                        else None
                        for point in gcj02_tail
                    ]
                item["map_version_id"] = getattr(track, "map_version_id", None)
                item["matched_lane_key"] = getattr(track, "matched_lane_key", None)
                item["source_lane_id"] = getattr(track, "source_lane_id", None)
                item["matched_link_id"] = getattr(track, "matched_link_id", None)
                item["movement_key"] = getattr(track, "movement_key", None)
                item["map_match_confidence"] = getattr(
                    track, "map_match_confidence", None
                )
            elif trajectory_enu:
                item["tracking_quality"] = "degraded"
                item["quality_reasons"] = ["trajectory_point_alignment_mismatch"]

            active.append(item)

        active.sort(
            key=lambda item: (
                -float(item.get("timestamp_last") or 0.0),
                int(item.get("track_id") or 0),
            )
        )
        limit = max(getattr(self, "_realtime_trajectory_max_tracks", 200), 1)
        return active[:limit]

    def _build_candidate_trajectories(self, frame_element: FrameElement) -> list[dict]:
        """Serialize only the bounded candidate preview contract for realtime BEV."""
        scalar_keys = (
            "track_id",
            "association_id",
            "tracking_method",
            "tracking_quality",
            "quality_status",
            "formal_analytics_eligible",
            "quality_reasons",
            "flight_phase",
            "flight_segment_id",
            "anchor_gcj02",
            "vehicle_class",
            "yolo_class_id",
            "yolo_class_name",
        )
        sequence_keys = (
            "trajectory_px",
            "trajectory_bbox_center_px",
            "trajectory_enu_m",
            "trajectory_gcj02",
            "trajectory_timestamps_sec",
            "trajectory_frame_nums",
        )
        tail_points = max(getattr(self, "_active_trajectory_tail_points", 30), 1)
        result = []
        for candidate in getattr(frame_element, "candidate_trajectories", None) or []:
            if not isinstance(candidate, dict):
                continue
            item = {key: candidate[key] for key in scalar_keys if key in candidate}
            for key in sequence_keys:
                values = candidate.get(key)
                if isinstance(values, (list, tuple)):
                    item[key] = values[-tail_points:]
            result.append(item)
        limit = max(getattr(self, "_realtime_trajectory_max_tracks", 200), 1)
        return result[:limit]

    def publish_completed_tracks(self, frame_element: FrameElement) -> int:
        """Publish completed tracks before a terminal sentinel closes the publisher."""
        completed_tracks = getattr(frame_element, "completed_tracks", None) or []
        if getattr(self, "storage_profile", "live") == "replay_v2":
            if not completed_tracks:
                return 0
            archive = getattr(self, "trajectory_archive", None)
            if archive is None:
                raise RuntimeError("replay_v2 trajectory archive is not configured")
            published = 0
            for track in completed_tracks:
                from services.IncrementalTrajectoryArchive import publish_segment
                with stage("egress.publish_segment"):
                    published += publish_segment(self, frame_element, track)
            return published
        published = 0
        for track in completed_tracks:
            termination_reason = track.get("termination_reason")
            if not termination_reason:
                logger.warning(
                    "Skipped track_complete without termination reason: pipeline=%s track=%s",
                    getattr(self, "pipeline_id", None),
                    track.get("track_id"),
                )
                continue
            message = {"intersection_id": self.intersection_id, **track}
            deterministic_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    "traffic-analyzer:uav_track_complete:"
                    f"{getattr(self, 'pipeline_id', None)}:{track.get('track_id')}",
                )
            )
            message = self._canonical_envelope(
                "uav_track_complete",
                message,
                frame_element,
                message_id=deterministic_id,
            )
            self._enqueue(self.track_complete_topic, message, durable=True)
            published += 1
            logger.debug(
                "KAFKA enqueued track_complete: id=%s topic=%s",
                track.get("track_id"),
                self.track_complete_topic,
            )
        return published

    def seal_replay_mission(
        self,
        frame_element: FrameElement,
        *,
        termination_reason: str,
    ) -> int:
        """Publish final journeys exactly once after a natural EOF seal."""
        if getattr(self, "storage_profile", "live") != "replay_v2":
            return 0
        archive = getattr(self, "trajectory_archive", None)
        if archive is None or not self.mission_topic:
            raise RuntimeError("replay_v2 mission publisher is not configured")
        from services.IncrementalTrajectoryArchive import publish_manifest
        return publish_manifest(self, frame_element, termination_reason)

    def _seal_sampled_outbox(self, frame, archive, reason):
        import json

        directory = archive._mission_dir(self.mission_id)
        cache = directory / "sealed-outbox.json"
        if cache.exists():
            messages = json.loads(cache.read_text())
        else:
            clock = self._canonical_envelope("uav_replay_mission", {}, frame)
            sealed = archive.seal_mission(
                self.mission_id,
                termination_reason=reason,
                ended_at=clock["occurred_at"],
            )
            messages = []
            for journey in sealed["journeys"]:
                identity = str(
                    uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"traffic-analyzer:uav-replay-v2:{self.mission_id}:{journey['track_id']}",
                    )
                )
                message = self._canonical_envelope(
                    "uav_track_complete",
                    {
                        "intersection_id": self.intersection_id,
                        "archive_schema_version": sealed["schema_version"],
                        **journey,
                    },
                    frame,
                    message_id=identity,
                )
                message["schema_version"] = "uav_track_complete/replay-v2"
                messages.append([self.track_complete_topic, message])
            identity = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"traffic-analyzer:uav-replay-v2-mission:{self.mission_id}:sealed",
                )
            )
            message = self._canonical_envelope(
                "uav_replay_mission",
                {k: v for k, v in sealed.items() if k != "journeys"},
                frame,
                message_id=identity,
            )
            message["schema_version"] = "uav_replay_mission/v2"
            messages.append([self.mission_topic, message])
            for topic, message in messages:
                if message["msg_type"] == "uav_replay_mission":
                    message["occurred_at"] = sealed["ended_at_utc"]
                message["trace_id"] = str(
                    uuid.uuid5(uuid.NAMESPACE_URL, message["message_id"] + ":trace")
                )
            from utils_local.track_message_codec import pack_track_message

            messages = [
                [topic, pack_track_message(message)] for topic, message in messages
            ]
            temporary = cache.with_suffix(".tmp")
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(messages, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, cache)
        for topic, message in messages:
            if str(message["data"].get("mission_id")) != str(self.mission_id):
                raise ValueError("sealed outbox Mission mismatch")
            self._enqueue(topic, message, durable=True)
        return len(messages) - 1

    def publish_replay_mission_started(
        self,
        frame_element: FrameElement,
        manifest: dict,
    ) -> int:
        """Publish the Mission lineage before any realtime facts can arrive."""
        if getattr(self, "storage_profile", "live") != "replay_v2":
            return 0
        if getattr(self, "_replay_start_published", False):
            return 0
        if not self.mission_topic:
            raise RuntimeError("replay_v2 mission publisher is not configured")
        start = float(manifest["observed_start_source_sec"])
        self._replay_source_start_sec = start
        message = self._canonical_envelope(
            "uav_replay_mission",
            {
                "schema_version": manifest.get("schema_version"),
                "mission_id": self.mission_id,
                "source_profile_id": self.source_profile_id,
                "pipeline_id": self.pipeline_id,
                "run_id": self.run_id,
                "status": "running",
                "duration_sec": 0.0,
                "source_point_count": 0,
                "retained_point_count": 0,
                "journey_count": 0,
                "behavior_count": 0,
                "coordinate_coverage_ratio": 0.0,
                "algorithm_versions": {},
                "accuracy": {
                    key: "not_evaluated"
                    for key in (
                        "idf1",
                        "hota",
                        "id_switch",
                        "position_rmse",
                        "speed_mae",
                        "reid_accuracy",
                    )
                },
            },
            frame_element,
            message_id=str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"traffic-analyzer:uav-replay-v2-mission:{self.mission_id}:started",
                )
            ),
        )
        message["schema_version"] = "uav_replay_mission/v2"
        self._enqueue(self.mission_topic, message, durable=True)
        self._replay_start_published = True
        return 1

    def mark_replay_mission_incomplete(self, *, failure_reason: str) -> int:
        """Persist and publish a diagnosable incomplete Mission when EOF is lost."""

        if getattr(self, "storage_profile", "live") != "replay_v2":
            publisher = getattr(self, "publisher", None)
            if publisher is not None:
                publisher.close()
            return 0
        archive = getattr(self, "trajectory_archive", None)
        frame = getattr(self, "_last_replay_frame", None)
        if archive is None or frame is None or not self.mission_topic:
            return 0
        manifest = archive.mark_incomplete(
            self.mission_id,
            failure_reason=failure_reason,
        )
        start = float(manifest.get("observed_start_source_sec", frame.timestamp))
        end = float(manifest.get("observed_end_source_sec", frame.timestamp))
        self._replay_source_start_sec = start
        mission_message = self._canonical_envelope(
            "uav_replay_mission",
            {
                "schema_version": manifest.get("schema_version"),
                "mission_id": self.mission_id,
                "source_profile_id": self.source_profile_id,
                "pipeline_id": self.pipeline_id,
                "run_id": self.run_id,
                "status": "incomplete",
                "duration_sec": max(0.0, end - start),
                "source_point_count": int(manifest.get("recorded_point_count") or 0),
                "retained_point_count": 0,
                "journey_count": 0,
                "behavior_count": 0,
                "coordinate_coverage_ratio": 0.0,
                "failure_reason": failure_reason,
                "algorithm_versions": {},
                "accuracy": {
                    key: "not_evaluated"
                    for key in (
                        "idf1",
                        "hota",
                        "id_switch",
                        "position_rmse",
                        "speed_mae",
                        "reid_accuracy",
                    )
                },
            },
            frame,
            message_id=str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"traffic-analyzer:uav-replay-v2-mission:{self.mission_id}:incomplete",
                )
            ),
        )
        mission_message["schema_version"] = "uav_replay_mission/v2"
        self._enqueue(self.mission_topic, mission_message, durable=True)
        publisher = getattr(self, "publisher", None)
        if publisher is not None:
            publisher.close()
        return 1

    @profile_time
    def process(self, frame_element: FrameElement):
        # 如果是VideoEndBreakElement而不是FrameElement则退出处理
        if isinstance(frame_element, VideoEndBreakElement):
            publisher = getattr(self, "publisher", None)
            if publisher is not None:
                final_delivery = publisher.close(
                    timeout_sec=getattr(self, "shutdown_drain_timeout_sec", 120.0)
                )
                logger.info("Kafka publisher closed: %s", final_delivery)
                if final_delivery.get("durable_pending", 0):
                    raise RuntimeError(
                        f"Kafka EOF drain incomplete: {final_delivery['durable_pending']} durable messages remain in spool"
                    )
            archive = getattr(self, "trajectory_archive", None)
            if (
                archive is not None
                and getattr(archive, "sampling_policy", None) is not None
            ):
                pass  # incremental archives remain until database receipt and retention
            return frame_element

        if getattr(self, "storage_profile", "live") == "replay_v2":
            archive = getattr(self, "trajectory_archive", None)
            if archive is None:
                raise RuntimeError("replay_v2 trajectory archive is not configured")
            manifest = archive.begin_mission(
                mission_id=self.mission_id,
                source_profile_id=self.source_profile_id,
                intersection_id=self.intersection_id,
                source_timestamp_sec=frame_element.timestamp,
            )
            self._replay_source_start_sec = float(manifest["observed_start_source_sec"])
            self._last_replay_frame = frame_element
            self.publish_replay_mission_started(frame_element, manifest)
            from services.IncrementalTrajectoryArchive import relation_worker
            relation_worker(self).observe(
                (getattr(frame_element, 'active_tracks', None) or {}).values(),
                source_time=float(frame_element.timestamp),
                closing=getattr(frame_element, 'completed_tracks', None) or ())

        current_time = getattr(frame_element, "fact_wall_time", None) or time.time()
        timestamp = frame_element.timestamp
        current_fps = getattr(frame_element, "pipeline_fps", None)
        if current_fps is None:
            current_fps = self._compute_fps()

        if self.last_send_time is None or frame_element.frame_num == 1:
            self.last_send_time = current_time

        if (
            current_time - self.last_send_time > self.how_often_sec
            or self.last_send_time == current_time
        ):
            cars_amount = frame_element.info.get("cars_amount")
            roads_activity = frame_element.info.get("roads_activity") or {}
            formal_eligible = (
                bool(getattr(frame_element, "formal_analytics_eligible", False))
                if getattr(frame_element, "geo_reference_quality", None) is not None
                else True
            )

            # T-201: 动态道路数 — 从 roads_activity dict 构建数组
            roads_array = []
            for road_id in sorted(roads_activity.keys()):
                val = roads_activity[road_id]
                roads_array.append(
                    {
                        "id": road_id,
                        "activity": round(val, 2)
                        if timestamp >= self.buffer_analytics_sec
                        else None,
                    }
                )

            # Congestion is derived from generic vehicle, direction and speed
            # facts.  Missing lane/link matching must not suppress it.
            congestion_index = self._compute_congestion_index(
                int(cars_amount or 0), roads_activity, frame_element
            )
            tracking_diagnostics = getattr(frame_element, "tracking_diagnostics", None)
            if isinstance(tracking_diagnostics, dict):
                tracking_diagnostics = {
                    key: value
                    for key, value in tracking_diagnostics.items()
                    if not key.startswith("shadow_")
                }
            geo_quality = getattr(frame_element, "geo_reference_quality", None)
            active_trajectories = self._build_active_trajectories(frame_element)
            candidate_trajectories = self._build_candidate_trajectories(frame_element)
            realtime_limit = max(
                getattr(self, "_realtime_trajectory_max_tracks", 200), 1
            )
            # The configured limit covers active + candidate together.  Leaving the
            # active list uncapped lets a dense scene push the stats message past
            # the ~950KB Kafka transport budget, and the detector then dies with
            # "logical trajectory requires chunking" instead of shedding tracks.
            active_trajectories = active_trajectories[:realtime_limit]
            candidate_trajectories = candidate_trajectories[
                : max(0, realtime_limit - len(active_trajectories))
            ]
            eligible_active_track_count = len(mature_tracks_of(frame_element))
            candidate_source_count = len(
                getattr(frame_element, "candidate_trajectories", None) or []
            )
            inference_context = dict(
                getattr(frame_element, "inference_context", None) or {}
            )
            if inference_context:
                inference_context["frame_stride"] = int(
                    getattr(frame_element, "source_frame_stride", 1)
                )
            data = {
                "camera_id": f"id_{self.camera_id}",
                "cars": cars_amount,
                "intersection_id": self.intersection_id,
                # ── 前端所需字段：FPS / 推理 / 跟踪 / 累计 ──
                "fps": current_fps,
                "inference_ms": getattr(frame_element, "inference_ms", 0),
                "pipeline_processing_ms": round(
                    max(
                        0.0,
                        (current_time - float(frame_element.timestamp_date)) * 1000.0,
                    ),
                    1,
                ),
                "inference_context": inference_context or None,
                "recognition_diagnostics": self._recognition_diagnostics(frame_element),
                "source_capture_time": getattr(
                    frame_element, "source_capture_time", None
                ),
                "source_drop_count": getattr(frame_element, "source_drop_count", 0),
                "source_drop_reason": getattr(
                    frame_element, "source_drop_reason", None
                ),
                "active_tracks": len(active_tracks_of(frame_element)),
                "eligible_active_tracks": eligible_active_track_count,
                "candidate_tracks": candidate_source_count,
                "realtime_trajectory_max_tracks": realtime_limit,
                "active_trajectories_truncated": max(
                    0, eligible_active_track_count - len(active_trajectories)
                ),
                "candidate_trajectories_truncated": max(
                    0, candidate_source_count - len(candidate_trajectories)
                ),
                "total_vehicles": cars_amount,
                "active_trajectories": active_trajectories,
                "candidate_trajectories": candidate_trajectories,
                # T-201: 动态道路数组（替代 road_1..road_5）
                "roads": roads_array,
                "road_polygons": frame_element.roads_info,
                # T-203: 多因子拥堵指数
                "congestion_index": congestion_index,
                "flight_phase": getattr(frame_element, "flight_phase", None),
                "flight_segment_id": getattr(frame_element, "flight_segment_id", None),
                "geo_reference_quality": geo_quality,
                "tracking_diagnostics": tracking_diagnostics,
                "formal_analytics_eligible": formal_eligible,
                "trajectory_output_eligible": bool(
                    getattr(frame_element, "trajectory_output_eligible", False)
                ),
                "geo_analytics_eligible": bool(
                    getattr(frame_element, "geo_analytics_eligible", False)
                ),
                "road_analytics_eligible": bool(
                    getattr(frame_element, "road_analytics_eligible", False)
                ),
                "tcc_analytics_eligible": bool(
                    getattr(frame_element, "tcc_analytics_eligible", False)
                ),
                **self._delivery_snapshot(),
            }
            # The V2 metric store persists only scalar samples, while these bounded
            # tails stay on Kafka/WebSocket for the current Pipeline's live BEV.
            # Sealed historical points still have one durable path through the
            # MissionTrajectoryArchive.
            snapshot_threshold = getattr(
                self, "_event_snapshot_congestion_threshold", 4.0
            )
            snapshot_samples = getattr(self, "_event_snapshot_consecutive_samples", 30)
            if congestion_index is not None and congestion_index > snapshot_threshold:
                self._congestion_snapshot_count = (
                    getattr(self, "_congestion_snapshot_count", 0) + 1
                )
                if self._congestion_snapshot_count == snapshot_samples:
                    snapshot = self._encode_annotation_snapshot(frame_element)
                    if snapshot:
                        data["event_snapshot_jpeg"] = snapshot[
                            "annotation_snapshot_jpeg"
                        ]
                        data["event_snapshot_width"] = snapshot[
                            "annotation_snapshot_width"
                        ]
                        data["event_snapshot_height"] = snapshot[
                            "annotation_snapshot_height"
                        ]
                    data["event_rule"] = {
                        "rule_id": "congestion.sustained.v1",
                        "threshold": snapshot_threshold,
                        "consecutive_samples": snapshot_samples,
                    }
            else:
                self._congestion_snapshot_count = 0

            # 向后兼容：保留 road_1..road_N 字段（最多 8 条，不足的为 None）
            for road_id in range(1, max(len(roads_activity) + 1, 6)):
                val = roads_activity.get(road_id)
                data[f"road_{road_id}"] = (
                    round(val, 2)
                    if (val is not None and timestamp >= self.buffer_analytics_sec)
                    else None
                )

            # 扩展字段：方向流量统计（始终输出）
            direction_stats = getattr(frame_element, "direction_stats", None)
            if direction_stats:
                data["direction_flow"] = direction_stats
                data["queue_count"] = getattr(frame_element, "queue_count", 0)
                # 计算整体平均车速
                all_speeds = []
                for d in ["straight", "left_turn", "right_turn", "u_turn"]:
                    if d not in direction_stats:
                        continue
                    speed = direction_stats[d].get("avg_speed_kmh")
                    if isinstance(speed, (int, float)):
                        all_speeds.append(float(speed))
                data["avg_speed_kmh"] = (
                    round(sum(all_speeds) / len(all_speeds), 1) if all_speeds else None
                )

            # 扩展字段：车道级统计 — 向下兼容统一输出
            # 优先级：人工标注 > 模型检测 > 自动推断
            lane_stats = getattr(frame_element, "lane_stats", None)
            inferred_lanes = getattr(frame_element, "inferred_lanes", None)
            lane_source = getattr(frame_element, "lane_source", None)
            data["lane_stats"] = lane_stats  # 原始格式保留（向后兼容）

            if lane_stats:
                # 来源：人工标注 或 模型检测（LaneAnalysisNode 统一输出）
                data["lane_source"] = lane_source if lane_source else "manual"
                data["lanes"] = [
                    {
                        "lane_id": lid,
                        "name": f"车道 {lid}",
                        "direction": "unknown",
                        "flow_veh_per_min": v.get("count", 0),
                        "avg_speed_kmh": v.get("avg_speed_kmh", 0),
                        "queue_length_m": v.get("queue_length_m", 0),
                        "stopped_count": v.get("stopped_count", 0),
                        "headway_sec": round(60.0 / v["count"], 1)
                        if v.get("count", 0) > 0
                        else None,
                    }
                    for lid, v in lane_stats.items()
                ]
            elif inferred_lanes:
                # 来源：自动推断
                data["lane_source"] = "auto"
                data["inferred_lanes"] = {
                    lane_id: {
                        "label": lane.label,
                        "direction_class": lane.direction_class,
                        "count": lane.count,
                        "avg_speed_kmh": lane.avg_speed_kmh,
                        "queue_length_m": lane.queue_length_m,
                        "queue_length_px": lane.queue_length_px,
                        "queue_length_unit": lane.queue_length_unit,
                        "queue_length_method": lane.queue_length_method,
                        "stopped_count": lane.stopped_count,
                        "flow_per_min": lane.flow_per_min,
                        "avg_headway_sec": lane.avg_headway_sec,
                    }
                    for lane_id, lane in inferred_lanes.items()
                }
                data["lanes"] = [
                    {
                        "lane_id": lane_id,
                        "name": lane.label,
                        "direction": lane.direction_class,
                        "flow_veh_per_min": lane.flow_per_min,
                        "avg_speed_kmh": lane.avg_speed_kmh,
                        "queue_length_m": lane.queue_length_m,
                        "queue_length_px": lane.queue_length_px,
                        "queue_length_unit": lane.queue_length_unit,
                        "queue_length_method": lane.queue_length_method,
                        "stopped_count": lane.stopped_count,
                        "headway_sec": lane.avg_headway_sec,
                    }
                    for lane_id, lane in inferred_lanes.items()
                ]
            else:
                data["lane_source"] = None

            # 扩展字段：冲突事件
            conflicts = getattr(frame_element, "conflict_events", None)
            data["conflict_count"] = sum(
                1 for event in (conflicts or []) if is_business_tcc_event(event)
            )
            data["analytics_schedule"] = getattr(frame_element, "analytics_schedule", None)
            data["analysis_freshness"] = getattr(frame_element, "analysis_freshness", None)
            data["motion_policy"] = getattr(frame_element, "motion_policy", None)
            data["lane_change_diagnostics"] = getattr(frame_element, "lane_change_diagnostics", None)
            data["tcc_diagnostics"] = getattr(frame_element, "tcc_diagnostics", None)

            # 扩展字段：无人机位置（运动补偿）
            anchor = getattr(frame_element, "anchor_gcj02", None)
            drone_disp = getattr(frame_element, "drone_displacement_m", None)
            if anchor and drone_disp is not None:
                longitude, latitude = enu_to_gcj02(drone_disp[0], drone_disp[1], anchor)
                data["position_gcj02"] = {
                    "longitude": round(longitude, 8),
                    "latitude": round(latitude, 8),
                }
                data["anchor_gcj02"] = [round(anchor[0], 8), round(anchor[1], 8)]
                data["position_enu_m"] = {
                    "easting_m": round(float(drone_disp[0]), 2),
                    "northing_m": round(float(drone_disp[1]), 2),
                }
                data["coordinate_system"] = "GCJ02"
            data["is_hovering"] = getattr(frame_element, "is_hovering", False)
            if self._needs_hover_annotation_snapshot(frame_element):
                snapshot = self._encode_annotation_snapshot(frame_element)
                if snapshot:
                    data.update(snapshot)

            # T-101: 异步发送（替代同步 .get(timeout=1)）
            self._enqueue(
                self.topic_name,
                self._canonical_envelope("uav_stats", data, frame_element),
            )
            logger.info(
                f"KAFKA enqueued stats: topic={self.topic_name} cars={cars_amount}"
            )
            self.last_send_time = current_time
            frame_element.send_to_kafka = True

        # 发布完成轨迹到独立topic（T-101: 异步发送）
        self.publish_completed_tracks(frame_element)

        # 冲突事件必须等待进程 3 的真实 ShowNode 输出。这里只冻结 canonical
        # 信封并随 FrameElement 传递；禁止在 Kafka 进程内重绘证据帧。
        conflict_events = getattr(frame_element, "conflict_events", None)
        pending_tcc_envelopes = []
        if conflict_events:
            for event in conflict_events:
                event_msg = {"intersection_id": self.intersection_id, **event}
                event_msg = self._canonical_envelope(
                    "uav_conflict", event_msg, frame_element
                )
                pending_tcc_envelopes.append(event_msg)
        frame_element.pending_tcc_envelopes = pending_tcc_envelopes

        pending_enforcement_envelopes = []
        for clue in getattr(frame_element, "enforcement_clues", None) or []:
            event_msg = {"intersection_id": self.intersection_id, **clue}
            pending_enforcement_envelopes.append(
                self._canonical_envelope(
                    "uav_enforcement_clue", event_msg, frame_element
                )
            )
        frame_element.pending_enforcement_envelopes = pending_enforcement_envelopes

        # ── T-103: 遥测发布（5Hz 节流） ──
        telemetry = normalize_telemetry_position(
            getattr(frame_element, "telemetry", None)
        )
        if telemetry and (
            current_time - self._last_telemetry_time > self._telemetry_interval
        ):
            public_telemetry = {
                key: value
                for key, value in telemetry.items()
                if key not in {"latitude", "longitude", "lat", "lon"}
            }
            tel_msg = {
                "drone_id": getattr(self, "drone_id", f"drone_{self.camera_id}"),
                "intersection_id": self.intersection_id,
                **public_telemetry,
            }
            tel_msg = self._canonical_envelope("uav_telemetry", tel_msg, frame_element)
            self._enqueue(self.telemetry_topic, tel_msg)
            self._last_telemetry_time = current_time
            logger.debug(f"KAFKA enqueued telemetry: topic={self.telemetry_topic}")

        return frame_element
