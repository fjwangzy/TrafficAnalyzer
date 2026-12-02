"""Persistent FlightPlan/Mission orchestration behind one small interface."""

from __future__ import annotations

import asyncio
import re
import json
import hashlib
import hmac
import logging
import math
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from functools import lru_cache
from typing import Protocol
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.pipeline_options import DEFAULT_FRAME_STRIDE
from app.models.enforcement import EnforcementRule, EnforcementZone
from app.models.mission import (
    DroneRecord,
    FlightPlanRecord,
    MissionRecord,
    PipelineRecord,
    RoadContextSnapshot,
    TelemetrySourceRecord,
    VideoSourceRecord,
)
from app.schemas.mission import (
    DroneCreate,
    DroneUpdate,
    FlightPlanCreate,
    FlightPlanUpdate,
    MissionCreate,
    SourcePairCreate,
    SourcePairUpdate,
)
from app.services.pipeline_manager import detector_video_stream_url
from app.services.road_context import RoadContext
from app.services.recording_source import inspect_recording, recording_files_unchanged
from app.services.recording_results import lock_recording, recorded_identity, recording_write_lock, retire_result
from app.services.runtime_capabilities import capability_report_from_runtime_quality
from app.services.source_directory_scan import scan_source_directory
from utils_local.coordinates import normalize_telemetry_position

logger = logging.getLogger(__name__)


def resolve_tracking_profile(requested: str | None) -> tuple[str, str]:
    """Use the image-first tracker unless an operator explicitly requests rollback."""
    if requested is not None:
        return requested, "explicit_request"
    return "hover_cruise_v1", "default_hover_cruise"


class MissionError(RuntimeError):
    def __init__(self, detail: str, status_code: int = 422, code: str = "mission_invalid", **context):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.code = code
        self.context = context


class PipelineRuntimeAdapter(Protocol):
    async def start(self, **kwargs) -> dict: ...
    async def stop(self, pipeline_id: str) -> dict | None: ...
    def get(self, pipeline_id: str) -> dict | None: ...


class PipelineManagerAdapter:
    def __init__(self, manager):
        self._manager = manager

    async def start(self, **kwargs) -> dict:
        pipeline = await self._manager.start_pipeline(**kwargs)
        return pipeline.to_dict()

    async def preflight(self, **params) -> None:
        await self._manager.preflight_recording(
            params["video_src"], params["telemetry_file_path"]
        )

    async def stop(self, pipeline_id: str) -> dict | None:
        pipeline = await self._manager.stop_pipeline(pipeline_id)
        return pipeline.to_dict() if pipeline else None

    def get(self, pipeline_id: str) -> dict | None:
        pipeline = self._manager.get_pipeline(pipeline_id)
        return pipeline.to_dict() if pipeline else None


@dataclass(frozen=True)
class Occurrence:
    start_at: datetime
    end_at: datetime


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _now() -> datetime:
    return datetime.now(UTC)


def _runtime_missing_grace_expired(
    mission: MissionRecord,
    now: datetime,
    grace_sec: float | None = None,
) -> bool:
    started_at = _utc(mission.actual_start_at or mission.scheduled_start_at)
    missing_age = max(timedelta(0), _utc(now) - started_at)
    grace = (
        settings.mission_pipeline_missing_grace_sec
        if grace_sec is None
        else max(float(grace_sec), 0.0)
    )
    return missing_age >= timedelta(seconds=grace)


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise MissionError(f"unknown timezone: {name}", code="timezone_invalid") from exc


def schedule_occurrences(
    schedule: dict,
    timezone: str,
    start: datetime,
    end: datetime,
    limit: int = 100,
) -> list[Occurrence]:
    """Expand once/weekly schedules into UTC windows, including cross-midnight."""
    start, end = _utc(start), _utc(end)
    if schedule["type"] == "once":
        occurrence = Occurrence(_utc(datetime.fromisoformat(schedule["start_at"])), _utc(datetime.fromisoformat(schedule["end_at"])))
        return [occurrence] if occurrence.end_at >= start and occurrence.start_at <= end else []

    zone = _tz(timezone)
    local_cursor = start.astimezone(zone).date() - timedelta(days=1)
    local_end = end.astimezone(zone).date() + timedelta(days=1)
    effective_from = date.fromisoformat(schedule["effective_from"])
    effective_to = date.fromisoformat(schedule["effective_to"]) if schedule.get("effective_to") else None
    exceptions = {date.fromisoformat(value) for value in schedule.get("exceptions", [])}
    weekdays = set(schedule["weekdays"])
    local_start = time.fromisoformat(schedule["local_start"])
    local_finish = time.fromisoformat(schedule["local_end"])
    result: list[Occurrence] = []
    while local_cursor <= local_end and len(result) < limit:
        valid = (
            local_cursor >= effective_from
            and (effective_to is None or local_cursor <= effective_to)
            and local_cursor.weekday() in weekdays
            and local_cursor not in exceptions
        )
        if valid:
            begins = datetime.combine(local_cursor, local_start, zone)
            finish_date = local_cursor + timedelta(days=1) if local_finish <= local_start else local_cursor
            finishes = datetime.combine(finish_date, local_finish, zone)
            occurrence = Occurrence(begins.astimezone(UTC), finishes.astimezone(UTC))
            if occurrence.end_at >= start and occurrence.start_at <= end:
                result.append(occurrence)
        local_cursor += timedelta(days=1)
    return result


def _schedule_payload(schedule) -> dict:
    return schedule.model_dump(mode="json")


def _masked_location(location: str) -> str:
    parsed = urlsplit(location)
    if parsed.scheme and parsed.netloc:
        host = parsed.hostname or "hidden"
        port = f":{parsed.port}" if parsed.port else ""
        return f"{parsed.scheme}://{host}{port}/***"
    return Path(location).name or "***"


@lru_cache(maxsize=128)
def _recording_position(path: str, source_type: str, offset: float, fingerprint: tuple[int, int]) -> dict | None:
    # shortcut: read-only materials use size/mtime caching; add content hashes for mutable stores.
    from services.SrtTelemetryParser import SrtTelemetryParser
    from services.TelemetryFileReader import TelemetryFileReader

    reader = SrtTelemetryParser(path) if source_type == "srt" else TelemetryFileReader(path)
    for record in reader.records:
        timestamp = float(record.get("timestamp") or 0)
        lon, lat = float(record.get("longitude") or 0), float(record.get("latitude") or 0)
        if not math.isfinite(timestamp) or timestamp < offset or not (-180 <= lon <= 180 and -90 <= lat <= 90) or (lon == 0 and lat == 0):
            continue
        return {
            "position_gcj02": normalize_telemetry_position(record)["position_gcj02"],
            "coordinate_system": "GCJ02",
            "source_time_sec": timestamp,
            "recorded_at": record.get("recorded_at"),
        }
    return None


class SourceValidator:
    def __init__(self, roots: list[str] | None = None):
        project_root = Path(
            os.environ.get("PIPELINE_PROJECT_ROOT", Path(__file__).resolve().parents[3])
        ).resolve()
        self._project_root = project_root
        configured = roots if roots is not None else settings.uav_local_asset_roots
        self._roots = tuple(
            (project_root / root).resolve() if not Path(root).is_absolute() else Path(root).resolve()
            for root in configured
        )

    @property
    def roots(self) -> tuple[Path, ...]:
        return self._roots

    def local_path(self, location: str) -> Path:
        candidate = Path(location)
        return (self._project_root / candidate).resolve()

    def resolve_local(self, location: str, suffix: str | tuple[str, ...]) -> Path:
        resolved = self.local_path(location)
        suffixes = (suffix,) if isinstance(suffix, str) else suffix
        if resolved.suffix.lower() not in suffixes:
            raise MissionError(f"expected {'/'.join(suffixes)} source", code="source_type_mismatch")
        if not any(root == resolved or root in resolved.parents for root in self._roots):
            raise MissionError("source path is outside UAV_LOCAL_ASSET_ROOTS", code="source_outside_allowlist")
        if not resolved.is_file() or not os.access(resolved, os.R_OK):
            raise MissionError("source file is missing or unreadable", code="source_unreadable")
        return resolved

    @staticmethod
    def validate_dji_json(path: Path) -> None:
        try:
            with path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise MissionError("DJI telemetry JSON cannot be parsed", code="telemetry_json_invalid") from exc
        records = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(records, list) or not records:
            raise MissionError("DJI telemetry JSON has no records", code="telemetry_json_empty")
        sample = records[0]
        if not isinstance(sample, dict) or not (
            {"time", "value"}.issubset(sample) or "timestamp" in sample
        ):
            raise MissionError("DJI telemetry JSON schema is unsupported", code="telemetry_json_schema_invalid")

    def validate(self, video: VideoSourceRecord, telemetry: TelemetrySourceRecord) -> tuple[str, str | None]:
        try:
            if video.mode != telemetry.mode:
                raise MissionError("video and telemetry modes differ", code="source_mode_mismatch")
            if video.mode == "local":
                self.resolve_local(video.location, ".mp4")
                scan_error = ((telemetry.config or {}).get("directory_scan") or {}).get("error")
                if scan_error:
                    return "invalid", scan_error
                if telemetry.source_type == "srt":
                    self.resolve_local(telemetry.location, ".srt")
                elif telemetry.source_type == "file":
                    path = self.resolve_local(telemetry.location, (".json", ".txt"))
                    self.validate_dji_json(path)
                else:
                    raise MissionError("local telemetry must use srt or file", code="source_type_mismatch")
                if (telemetry.config or {}).get("known_degradation"):
                    return "degraded", telemetry.config["known_degradation"]
                return "valid", None
            if urlsplit(video.location).scheme.lower() != "rtsp":
                raise MissionError("realtime video must use rtsp", code="video_scheme_invalid")
            if urlsplit(telemetry.location).scheme.lower() not in {"mqtt", "mqtts"}:
                raise MissionError("realtime telemetry must use mqtt", code="telemetry_scheme_invalid")
            return "degraded", "realtime_reachability_unverified"
        except MissionError as exc:
            return "invalid", exc.code

    def recording_position(self, telemetry: TelemetrySourceRecord) -> dict | None:
        if telemetry.mode != "local" or telemetry.source_type not in {"srt", "file"}:
            return None
        try:
            path = self.resolve_local(telemetry.location, ".srt" if telemetry.source_type == "srt" else (".json", ".txt"))
            offset = float((telemetry.config or {}).get("time_offset_sec") or 0)
            if not math.isfinite(offset):
                return None
            stat = path.stat()
            return _recording_position(str(path), telemetry.source_type, offset, (stat.st_mtime_ns, stat.st_size))
        except (MissionError, OSError, ValueError, TypeError):
            return None
        except Exception:
            logger.exception("Recording position unavailable for source %s", getattr(telemetry, "profile_id", "unknown"))
            return None


class MissionOrchestrator:
    """Own persistence, scheduling, recovery, and PipelineManager coordination."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        pipeline: PipelineRuntimeAdapter,
        road_context: RoadContext,
        poll_sec: float = 5.0,
        source_validator: SourceValidator | None = None,
    ):
        self._sessions = session_factory
        self._pipeline = pipeline
        self._road_context = road_context
        self._poll_sec = poll_sec
        self._validator = source_validator or SourceValidator()
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        await self.recover()
        self._task = asyncio.create_task(self._loop(), name="uav-mission-scheduler")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("mission scheduler iteration failed")
            await asyncio.sleep(self._poll_sec)

    # -- Read interface -------------------------------------------------

    async def list_drones(self) -> list[dict]:
        async with self._sessions() as session:
            rows = (await session.execute(select(DroneRecord).order_by(DroneRecord.id))).scalars().all()
            result = []
            for row in rows:
                payload = self._drone_dict(row)
                if row.default_inter_id:
                    context = (
                        await session.execute(
                            select(RoadContextSnapshot)
                            .where(RoadContextSnapshot.inter_id == row.default_inter_id)
                            .order_by(RoadContextSnapshot.created_at.desc())
                            .limit(1)
                        )
                    ).scalar_one_or_none()
                    if context:
                        payload["default_road_data_version"] = context.road_data_version
                        payload["intersection_name"] = (
                            (context.payload or {}).get("intersection") or {}
                        ).get("name") or row.default_inter_id
                        payload["road_context_quality"] = context.quality_status
                result.append(payload)
            return result

    async def get_drone(self, drone_id: str) -> dict:
        async with self._sessions() as session:
            row = await session.get(DroneRecord, drone_id)
            if row is None:
                raise MissionError("drone not found", 404, "drone_not_found")
            return self._drone_dict(row)

    async def list_sources(self, drone_id: str | None = None) -> list[dict]:
        async with self._sessions() as session:
            stmt = select(VideoSourceRecord).order_by(VideoSourceRecord.created_at.desc())
            if drone_id:
                stmt = stmt.where(VideoSourceRecord.drone_id == drone_id)
            videos = (await session.execute(stmt)).scalars().all()
            result = []
            refreshed = False
            for video in videos:
                telemetry = (
                    await session.execute(
                        select(TelemetrySourceRecord).where(TelemetrySourceRecord.profile_id == video.profile_id)
                    )
                ).scalar_one_or_none()
                if telemetry:
                    if (
                        video.enabled and telemetry.enabled
                        and video.mode == telemetry.mode == "local"
                        and {video.validation_status, telemetry.validation_status} & {"invalid", "unknown"}
                    ):
                        status, code = await asyncio.to_thread(self._validator.validate, video, telemetry)
                        previous = (
                            video.validation_status, telemetry.validation_status,
                            video.validation_error_code, telemetry.validation_error_code,
                        )
                        if previous != (status, status, code, code):
                            video.validation_status = telemetry.validation_status = status
                            video.validation_error_code = telemetry.validation_error_code = code
                            video.validated_at = telemetry.validated_at = _now()
                            refreshed = True
                    payload = self._source_dict(video, telemetry)
                    payload["recording_position"] = (
                        await asyncio.to_thread(self._validator.recording_position, telemetry)
                        if video.enabled and telemetry.enabled and payload["validation_status"] in {"valid", "degraded"} else None
                    )
                    result.append(payload)
            if refreshed:
                await session.commit()
            return result

    async def list_plans(self) -> list[dict]:
        async with self._sessions() as session:
            rows = (await session.execute(select(FlightPlanRecord).order_by(FlightPlanRecord.created_at.desc()))).scalars().all()
            return [self._plan_dict(row) for row in rows]

    async def get_plan(self, plan_id: str) -> dict:
        async with self._sessions() as session:
            plan = await session.get(FlightPlanRecord, plan_id)
            if plan is None:
                raise MissionError("flight plan not found", 404, "flight_plan_not_found")
            return self._plan_dict(plan)

    async def list_missions(self, status: str | None = None) -> list[dict]:
        async with self._sessions() as session:
            stmt = select(MissionRecord).order_by(MissionRecord.created_at.desc())
            if status:
                stmt = stmt.where(MissionRecord.status == status)
            rows = (await session.execute(stmt)).scalars().all()
            return [await self._mission_dict(session, row) for row in rows]

    async def get_mission(self, mission_id: str) -> dict:
        async with self._sessions() as session:
            mission = await session.get(MissionRecord, mission_id)
            if mission is None:
                raise MissionError("mission not found", 404, "mission_not_found")
            return await self._mission_dict(session, mission)

    async def preview(self, plan_id: str, count: int = 10, from_at: datetime | None = None) -> list[dict]:
        async with self._sessions() as session:
            plan = await session.get(FlightPlanRecord, plan_id)
            if plan is None:
                raise MissionError("flight plan not found", 404, "flight_plan_not_found")
            start = _utc(from_at or _now())
            occurrences = schedule_occurrences(plan.schedule, plan.timezone, start, start + timedelta(days=90), count)
            return [{"start_at": item.start_at.isoformat(), "end_at": item.end_at.isoformat()} for item in occurrences[:count]]

    # -- Mutation interface ---------------------------------------------

    async def create_drone(self, body: DroneCreate) -> dict:
        async with self._sessions() as session:
            if await session.get(DroneRecord, body.id):
                raise MissionError("drone already exists", 409, "drone_exists")
            row = DroneRecord(**body.model_dump())
            session.add(row)
            await session.commit()
            return self._drone_dict(row)

    async def scan_sources(self) -> dict:
        try:
            return await scan_source_directory(self._sessions, self._validator)
        except OSError as exc:
            raise MissionError("无法读取已配置的视频目录", 503, "source_scan_unavailable") from exc

    async def update_drone(self, drone_id: str, body: DroneUpdate) -> dict:
        async with self._sessions() as session:
            row = await session.get(DroneRecord, drone_id)
            if row is None:
                raise MissionError("drone not found", 404, "drone_not_found")
            self._check_revision(row.revision, body.revision)
            for key, value in body.model_dump(exclude={"revision"}, exclude_unset=True).items():
                setattr(row, key, value)
            row.revision += 1
            await session.commit()
            return self._drone_dict(row)

    async def create_source_pair(self, drone_id: str, body: SourcePairCreate) -> dict:
        async with self._sessions() as session:
            drone = await session.get(DroneRecord, drone_id)
            if drone is None:
                raise MissionError("drone not found", 404, "drone_not_found")
            profile_id = body.profile_id or _id("SRC")
            if await self._pair(session, profile_id):
                raise MissionError("source profile already exists", 409, "source_profile_exists")
            video = VideoSourceRecord(
                id=_id("VID"), profile_id=profile_id, drone_id=drone_id, mode=body.mode,
                source_type=body.video.source_type, location=body.video.location,
                credential_ref=body.video.credential_ref, enabled=body.enabled,
            )
            telemetry = TelemetrySourceRecord(
                id=_id("TEL"), profile_id=profile_id, drone_id=drone_id, mode=body.mode,
                source_type=body.telemetry.source_type, location=body.telemetry.location,
                credential_ref=body.telemetry.credential_ref,
                config=self._telemetry_config(body.telemetry), enabled=body.enabled,
            )
            session.add_all([video, telemetry])
            await session.flush()
            self._apply_validation(video, telemetry)
            if body.set_default:
                drone.default_video_source_id = video.id
                drone.default_telemetry_source_id = telemetry.id
                drone.revision += 1
            await session.commit()
            return self._source_dict(video, telemetry)

    async def update_source_pair(self, drone_id: str, profile_id: str, body: SourcePairUpdate) -> dict:
        async with self._sessions() as session:
            pair = await self._pair(session, profile_id)
            if pair is None or pair[0].drone_id != drone_id:
                raise MissionError("source profile not found", 404, "source_profile_not_found")
            video, telemetry = pair
            self._check_revision(max(video.revision, telemetry.revision), body.revision)
            if body.video:
                video.source_type, video.location, video.credential_ref = (
                    body.video.source_type, body.video.location, body.video.credential_ref
                )
            if body.telemetry:
                telemetry.source_type, telemetry.location, telemetry.credential_ref = (
                    body.telemetry.source_type, body.telemetry.location, body.telemetry.credential_ref
                )
                telemetry.config = self._telemetry_config(body.telemetry)
            if body.enabled is not None:
                video.enabled = telemetry.enabled = body.enabled
            video.revision += 1
            telemetry.revision += 1
            self._apply_validation(video, telemetry)
            if body.set_default:
                drone = await session.get(DroneRecord, drone_id)
                drone.default_video_source_id = video.id
                drone.default_telemetry_source_id = telemetry.id
                drone.revision += 1
            await session.commit()
            return self._source_dict(video, telemetry)

    async def validate_source_pair(self, drone_id: str, profile_id: str) -> dict:
        async with self._sessions() as session:
            pair = await self._pair(session, profile_id)
            if pair is None or pair[0].drone_id != drone_id:
                raise MissionError("source profile not found", 404, "source_profile_not_found")
            self._apply_validation(*pair)
            await session.commit()
            return self._source_dict(*pair)

    async def create_plan(self, body: FlightPlanCreate, actor_id: int | None = None) -> dict:
        async with self._sessions() as session:
            drone = await session.get(DroneRecord, body.drone_id)
            if drone is None:
                raise MissionError("drone not found", 404, "drone_not_found")
            pair = await self._pair(session, body.source_profile_id)
            if pair is None or pair[0].drone_id != body.drone_id:
                raise MissionError("source profile not found for drone", 422, "source_profile_invalid")
            tracking_profile, _ = resolve_tracking_profile(body.tracking_profile)
            _tz(body.timezone)
            row = FlightPlanRecord(
                id=_id("PLAN"), name=body.name, drone_id=body.drone_id,
                video_source_id=pair[0].id, telemetry_source_id=pair[1].id,
                inter_id=body.inter_id, road_data_version=body.road_data_version,
                ai_mode=body.ai_mode, tracking_profile=tracking_profile,
                schedule_type=body.schedule.type,
                schedule=_schedule_payload(body.schedule), timezone=body.timezone,
                state="draft", created_by=actor_id,
            )
            session.add(row)
            await session.commit()
            return self._plan_dict(row)

    async def update_plan(self, plan_id: str, body: FlightPlanUpdate) -> dict:
        async with self._sessions() as session:
            plan = await session.get(FlightPlanRecord, plan_id)
            if plan is None:
                raise MissionError("flight plan not found", 404, "flight_plan_not_found")
            if plan.state not in {"draft", "paused", "enabled"}:
                raise MissionError("flight plan cannot be edited in current state", code="plan_state_invalid")
            self._check_revision(plan.revision, body.revision)
            values = body.model_dump(exclude={"revision", "schedule", "source_profile_id"}, exclude_unset=True)
            for key, value in values.items():
                setattr(plan, key, value)
            if body.schedule is not None:
                plan.schedule = _schedule_payload(body.schedule)
                plan.schedule_type = body.schedule.type
            if body.source_profile_id is not None:
                pair = await self._pair(session, body.source_profile_id)
                if pair is None or pair[0].drone_id != plan.drone_id:
                    raise MissionError("source profile not found for drone", code="source_profile_invalid")
                plan.video_source_id, plan.telemetry_source_id = pair[0].id, pair[1].id
            _tz(plan.timezone)
            plan.revision += 1
            await session.commit()
            return self._plan_dict(plan)

    async def change_plan_state(self, plan_id: str, revision: int, action: str) -> dict:
        transitions = {
            "enable": ({"draft", "paused"}, "enabled"),
            "pause": ({"enabled"}, "paused"),
            "retire": ({"draft", "enabled", "paused", "completed"}, "retired"),
        }
        if action not in transitions:
            raise MissionError("unsupported flight plan action")
        async with self._sessions() as session:
            plan = await session.get(FlightPlanRecord, plan_id)
            if plan is None:
                raise MissionError("flight plan not found", 404, "flight_plan_not_found")
            self._check_revision(plan.revision, revision)
            allowed, target = transitions[action]
            if plan.state not in allowed:
                raise MissionError("flight plan action is not allowed", code="plan_state_invalid")
            if action == "enable":
                await self._validate_plan(session, plan)
                await self._reject_overlap(session, plan)
            plan.state = target
            plan.revision += 1
            await session.commit()
            return self._plan_dict(plan)

    async def delete_plan(self, plan_id: str) -> None:
        async with self._sessions() as session:
            plan = await session.get(FlightPlanRecord, plan_id)
            if plan is None:
                raise MissionError("flight plan not found", 404, "flight_plan_not_found")
            if plan.state != "draft":
                raise MissionError("only draft flight plans can be deleted", code="plan_state_invalid")
            await session.delete(plan)
            await session.commit()

    async def _recording(self, video, telemetry, direct=None) -> dict | None:
        if direct is None and (video is None or video.mode != "local"):
            return None
        try:
            path = self._validator.resolve_local(
                direct["video_src"] if direct else video.location, ".mp4"
            )
            source = direct.get("telemetry_source") if direct else telemetry.source_type
            telemetry_path = direct.get("telemetry_file_path") if direct else telemetry.location
            if telemetry_path and not source:
                source = "srt" if Path(telemetry_path).suffix.lower() == ".srt" else "file"
            if source not in {None, "srt", "file"} or bool(source) != bool(telemetry_path):
                raise ValueError("offline telemetry requires an SRT or file and its source type")
            sidecar = self._validator.resolve_local(
                telemetry_path, ".srt" if source == "srt" else (".json", ".txt")
            ) if telemetry_path else None
            config = direct if direct else (telemetry.config or {})
            offset = float(config.get("telemetry_time_offset_sec" if direct else "time_offset_sec") or 0)
            if not math.isfinite(offset):
                raise ValueError("recording telemetry time offset must be finite")
            recording = await asyncio.to_thread(inspect_recording, path, sidecar, source, offset)
            recording["telemetry_sync_tolerance_sec"] = config.get(
                "telemetry_sync_tolerance_sec" if direct else "sync_tolerance_sec"
            ) or 0.5
            recording["telemetry_camera_lens_policy"] = config.get("camera_lens_policy", "standard_wide_1x")
            return recording
        except (OSError, ValueError, TypeError) as exc:
            raise MissionError(str(exc), code="recording_preflight_failed") from exc

    async def _reserve_recording(
        self, session, mission, recording, request, confirmation=None, *, scheduled=False, drone_active=None
    ):
        sha256 = recording["video"]["sha256"]
        await lock_recording(session, sha256)
        history = list((await session.scalars(select(MissionRecord).where(
            recorded_identity(sha256),
            MissionRecord.superseded_at.is_(None),
        ).order_by(MissionRecord.created_at.desc(), MissionRecord.id.desc()))).all())
        previous = next((row for row in history if row.recording_sha256 == sha256), None)
        previous = previous or (history[0] if history else None)
        active = next((row for row in history if row.status in {"pending", "starting", "running"}), None)
        if active:
            if not scheduled:
                return active
            raise MissionError("recording already has an active Mission", 409, "recording_active",
                               previous_mission_id=active.id)
        if drone_active:
            raise MissionError(f"drone already has active mission {drone_active.id}", 409, "drone_mission_active")
        if mission.video_source_id:
            candidates = (await session.scalars(select(MissionRecord).where(
                MissionRecord.video_source_id == mission.video_source_id,
                MissionRecord.superseded_at.is_(None),
                MissionRecord.recording_sha256.is_(None),
                MissionRecord.status.not_in(("pending", "skipped")),
            ))).all()
            unverifiable = [
                row.id for row in candidates
                if not re.fullmatch(r"[0-9a-f]{64}", str(
                    ((row.context_snapshot.get("input_files") or {}).get("video") or {}).get("sha256")
                    or (row.context_snapshot.get("recording_identity_evidence") or {}).get("sha256") or ""
                ))
            ]
            if unverifiable:
                mission.context_snapshot = {
                    **mission.context_snapshot,
                    "recording_history_unverified_ids": sorted(unverifiable),
                }
        if previous:
            request_binding = json.dumps(
                [sha256, recording, sorted(row.id for row in history), mission.created_by, request], sort_keys=True
            ).encode()
            expected = hmac.new(
                settings.jwt_secret_key.encode(), request_binding, hashlib.sha256
            ).hexdigest()
            if scheduled or not confirmation or not hmac.compare_digest(confirmation, expected):
                raise MissionError(
                    "此视频已有检测记录。确认后将清空旧结果，再启动新任务。", 409,
                    "recording_confirmation_required",
                    confirmation_token=expected if not scheduled else None,
                    previous_mission_id=previous.id,
                    previous_status=previous.status,
                    previous_mission_ids=[row.id for row in history],
                    unverified_history_count=len(mission.context_snapshot.get("recording_history_unverified_ids", [])),
                    previous_started_at=previous.actual_start_at or previous.scheduled_start_at,
                    previous_ended_at=previous.actual_end_at,
                )
        elif confirmation:
            raise MissionError("recording confirmation is stale", 409, "recording_confirmation_stale")
        if not recording_files_unchanged(recording):
            raise MissionError("recording files changed during preflight", code="recording_preflight_failed")
        mission.context_snapshot = {**mission.context_snapshot, "recording": recording}
        params = await self._runtime_params(session, mission)
        preflight = getattr(self._pipeline, "preflight", None)
        if preflight:
            try:
                await preflight(**params)
            except (OSError, ValueError, RuntimeError) as exc:
                raise MissionError(str(exc), code="recording_preflight_failed") from exc
        if not recording_files_unchanged(recording):
            raise MissionError("recording files changed during preflight", code="recording_preflight_failed")
        if previous:
            await recording_write_lock(session, exclusive=True)
            for row in history:
                await retire_result(session, row)
            await session.flush()
        mission.recording_sha256 = sha256
        return None

    async def _launch_new_mission(self, session, mission, recording):
        session.add(mission)
        await session.flush()
        if recording:
            # Make result ownership visible to Kafka before the child can emit.
            await session.commit()
        await self._start_mission(session, mission)
        await session.commit()

    async def create_manual_mission(
        self, body: MissionCreate, actor_id: int | None = None, *, direct: dict | None = None
    ) -> dict:
        now = _now()
        end_at = _utc(body.scheduled_end_at) if body.scheduled_end_at else now + timedelta(hours=1)
        if end_at <= now:
            raise MissionError("scheduled_end_at must be in the future")
        async with self._sessions() as session:
            await lock_recording(session, "drone:" + body.drone_id)
            drone = await session.get(DroneRecord, body.drone_id)
            if drone is None:
                # Compatibility: persist previously implicit devices instead of recreating an in-memory truth.
                drone = DroneRecord(id=body.drone_id, name=body.drone_id, enabled=True)
                session.add(drone)
                await session.flush()
            if not drone.enabled:
                raise MissionError("drone is disabled", code="drone_disabled")
            snapshot: dict = {
                "quality_status": "unverified",
            }
            video_id = telemetry_id = None
            pair = None if direct else await self._pair(session, body.source_profile_id)
            if direct is None:
                if pair is None or pair[0].drone_id != body.drone_id:
                    raise MissionError("source profile not found for drone", code="source_profile_invalid")
                if any(not source.enabled or source.validation_status == "invalid" for source in pair):
                    raise MissionError("source profile is invalid", code="source_profile_invalid")
                video_id, telemetry_id = pair[0].id, pair[1].id
            recording = await self._recording(*(pair or (None, None)), direct)
            source_profile_id = body.source_profile_id
            if direct:
                source_profile_id = "SRC-" + recording["video"]["sha256"][:32].upper()
            snapshot["source_profile_id"] = source_profile_id
            active = await session.scalar(select(MissionRecord).where(
                MissionRecord.drone_id == body.drone_id,
                MissionRecord.status.in_(("pending", "starting", "running")),
            ).limit(1))
            if active and recording is None:
                raise MissionError(f"drone already has active mission {active.id}", 409, "drone_mission_active")
            tracking_profile, selection_reason = resolve_tracking_profile(
                body.tracking_profile
            )
            snapshot["tracking_profile"] = tracking_profile
            snapshot["tracking_profile_selection_reason"] = selection_reason
            if body.frame_stride is not None:
                snapshot["frame_stride"] = body.frame_stride
            features = settings.detection_features()
            snapshot["detection_features"] = features
            runtime_context = None
            if features["road"]:
                try:
                    runtime_context = await self._road_context.select_runtime(
                        body.inter_id,
                        source_profile_id,
                        road_data_version=body.road_data_version,
                        map_version_id=body.map_version_id,
                    )
                except LookupError as exc:
                    runtime_context = None
                    snapshot["road_context_selection"] = {
                        "status": "missing",
                        "reason": str(exc),
                    }
            resolved_road_data_version = body.road_data_version or "unverified"
            if runtime_context is not None:
                resolved_road_data_version = runtime_context.road_data_version
                snapshot["road_context_selection"] = {
                    "map_version_id": runtime_context.map_version_id,
                    "road_data_version": runtime_context.road_data_version,
                    "checksum": runtime_context.checksum,
                    "strategy": runtime_context.selection_strategy,
                }
            mission = MissionRecord(
                id=_id("MSN"), name=body.name or "手动 Mission", trigger_type="manual",
                drone_id=body.drone_id, video_source_id=video_id, telemetry_source_id=telemetry_id,
                inter_id=body.inter_id or "", road_data_version=resolved_road_data_version,
                scheduled_start_at=now, scheduled_end_at=end_at, status="starting",
                context_snapshot=snapshot, created_by=actor_id,
            )
            if recording:
                existing = await self._reserve_recording(
                    session, mission, recording,
                    {"create": body.model_dump(mode="json", exclude={"confirmation_token"}), "direct": direct},
                    body.confirmation_token, drone_active=active,
                )
                if existing:
                    return await self._mission_dict(session, existing)
            await self._launch_new_mission(session, mission, recording)
            return await self._mission_dict(session, mission)

    async def stop_mission(self, mission_id: str, reason: str) -> dict:
        async with self._sessions() as session:
            mission = await session.get(MissionRecord, mission_id)
            if mission is None:
                raise MissionError("mission not found", 404, "mission_not_found")
            if mission.status not in {"pending", "starting", "running"}:
                raise MissionError("mission cannot be stopped", code="mission_state_invalid")
            if mission.pipeline_id:
                await self._pipeline.stop(mission.pipeline_id)
            mission.status = "cancelled"
            mission.reason_code = "manual_stop"
            mission.error_message = reason
            mission.actual_end_at = _now()
            await self._sync_pipeline_stop(session, mission, "stopped")
            await session.commit()
            return await self._mission_dict(session, mission)

    async def retry_mission(self, mission_id: str, reason: str, actor_id: int | None = None, confirmation=None) -> dict:
        async with self._sessions() as session:
            original = await session.get(MissionRecord, mission_id)
            if original is None:
                raise MissionError("mission not found", 404, "mission_not_found")
            if original.status != "failed":
                raise MissionError("only failed missions can be retried", code="mission_state_invalid")
            now = _now()
            duration = max(original.scheduled_end_at - original.scheduled_start_at, timedelta(minutes=1))
            retry = MissionRecord(
                id=_id("MSN"), name=f"{original.name} · retry {original.retry_index + 1}",
                parent_mission_id=original.id, retry_index=original.retry_index + 1,
                trigger_type="retry", drone_id=original.drone_id,
                video_source_id=original.video_source_id, telemetry_source_id=original.telemetry_source_id,
                inter_id=original.inter_id, road_data_version=original.road_data_version,
                scheduled_start_at=now, scheduled_end_at=now + duration, status="starting",
                context_snapshot={**original.context_snapshot, "retry_reason": reason}, created_by=actor_id,
            )
            video = await session.get(VideoSourceRecord, retry.video_source_id) if retry.video_source_id else None
            telemetry = await session.get(TelemetrySourceRecord, retry.telemetry_source_id) if retry.telemetry_source_id else None
            old_recording = original.context_snapshot.get("recording")
            direct = None
            if old_recording and video is None:
                direct = {
                    "video_src": old_recording["video"]["path"],
                    "telemetry_source": old_recording["telemetry_source"],
                    "telemetry_file_path": old_recording["telemetry"]["path"] if old_recording["telemetry"] else None,
                    "telemetry_time_offset_sec": old_recording["telemetry_time_offset_sec"],
                    "telemetry_sync_tolerance_sec": old_recording["telemetry_sync_tolerance_sec"],
                }
            recording = await self._recording(video, telemetry, direct)
            await lock_recording(session, "drone:" + retry.drone_id)
            active = await session.scalar(select(MissionRecord).where(
                MissionRecord.drone_id == retry.drone_id,
                MissionRecord.status.in_(("pending", "starting", "running")),
            ).limit(1))
            if active and (recording is None or active.recording_sha256 != recording["video"]["sha256"]):
                raise MissionError(f"drone already has active mission {active.id}", 409, "drone_mission_active")
            if recording:
                existing = await self._reserve_recording(
                    session, retry, recording, {"retry": mission_id, "reason": reason}, confirmation
                )
                if existing:
                    return await self._mission_dict(session, existing)
            await self._launch_new_mission(session, retry, recording)
            return await self._mission_dict(session, retry)

    # -- Scheduler ------------------------------------------------------

    async def recover(self) -> None:
        await self.run_once(_now(), recovery=True)

    async def run_once(self, at: datetime | None = None, recovery: bool = False) -> int:
        now = _utc(at or _now())
        progressed = 0
        async with self._sessions() as session:
            due_to_stop = (
                await session.execute(
                    select(MissionRecord).where(
                        MissionRecord.status == "running", MissionRecord.scheduled_end_at <= now
                    )
                )
            ).scalars().all()
            for mission in due_to_stop:
                if mission.pipeline_id:
                    await self._pipeline.stop(mission.pipeline_id)
                mission.status = "completed"
                mission.reason_code = "window_ended"
                mission.actual_end_at = now
                await self._sync_pipeline_stop(session, mission, "stopped")
                progressed += 1

            if recovery:
                active = (
                    await session.execute(
                        select(MissionRecord).where(
                            MissionRecord.status.in_(["starting", "running"]),
                            MissionRecord.scheduled_start_at <= now,
                            MissionRecord.scheduled_end_at > now,
                        )
                    )
                ).scalars().all()
                for mission in active:
                    runtime = self._pipeline.get(mission.pipeline_id) if mission.pipeline_id else None
                    if not runtime or runtime.get("status") != "running":
                        await self._start_mission(session, mission)
                        progressed += 1
            else:
                active = (
                    await session.execute(
                        select(MissionRecord).where(
                            MissionRecord.status == "running",
                            MissionRecord.scheduled_end_at > now,
                        )
                    )
                ).scalars().all()
                for mission in active:
                    runtime = self._pipeline.get(mission.pipeline_id) if mission.pipeline_id else None
                    runtime_status = runtime.get("status") if runtime else None
                    if runtime_status == "stopped":
                        mission.status = "completed"
                        mission.reason_code = "source_eof"
                        mission.actual_end_at = now
                        await self._sync_pipeline_stop(session, mission, "stopped")
                        progressed += 1
                    elif runtime_status == "error":
                        mission.status = "failed"
                        mission.reason_code = "pipeline_error"
                        mission.error_message = str(runtime.get("error_message") or "pipeline exited unexpectedly")[:2000]
                        mission.actual_end_at = now
                        await self._sync_pipeline_stop(
                            session,
                            mission,
                            "error",
                            error_message=mission.error_message,
                        )
                        progressed += 1
                    elif runtime is None:
                        started_at = _utc(
                            mission.actual_start_at or mission.scheduled_start_at
                        )
                        missing_age = max(
                            timedelta(0),
                            now - started_at,
                        )
                        missing_is_terminal = _runtime_missing_grace_expired(
                            mission, now
                        )
                        logger.warning(
                            "Mission %s runtime %s unavailable %.1fs after startup "
                            "(grace=%.1fs, terminal=%s)",
                            mission.id,
                            mission.pipeline_id,
                            missing_age.total_seconds(),
                            settings.mission_pipeline_missing_grace_sec,
                            missing_is_terminal,
                        )
                        if not missing_is_terminal:
                            continue
                        mission.status = "failed"
                        mission.reason_code = "pipeline_runtime_missing"
                        mission.error_message = "pipeline runtime is missing before the scheduled window ended"
                        mission.actual_end_at = now
                        await self._sync_pipeline_stop(
                            session,
                            mission,
                            "error",
                            error_message=mission.error_message,
                        )
                        progressed += 1

            plans = (
                await session.execute(select(FlightPlanRecord).where(FlightPlanRecord.state == "enabled"))
            ).scalars().all()
            for plan in plans:
                occurrences = schedule_occurrences(
                    plan.schedule, plan.timezone, now - timedelta(days=1), now + timedelta(seconds=1), 16
                )
                for occurrence in occurrences:
                    if occurrence.start_at <= now < occurrence.end_at:
                        progressed += await self._materialize_occurrence(session, plan, occurrence, now)
                    elif recovery and occurrence.end_at <= now:
                        exists = await self._occurrence_mission(session, plan.id, occurrence.start_at)
                        if exists is None and plan.schedule_type == "once":
                            session.add(self._mission_from_plan(plan, occurrence, "skipped", "window_missed"))
                            progressed += 1
            await session.commit()
        return progressed

    async def _materialize_occurrence(
        self, session: AsyncSession, plan: FlightPlanRecord, occurrence: Occurrence, now: datetime
    ) -> int:
        key = f"{plan.id}:{occurrence.start_at.isoformat()}"
        lock = await session.scalar(text("SELECT pg_try_advisory_xact_lock(hashtext(:key))"), {"key": key})
        if not lock:
            return 0
        mission = await self._occurrence_mission(session, plan.id, occurrence.start_at)
        if mission is not None:
            return 0
        mission = self._mission_from_plan(plan, occurrence, "starting")
        video = await session.get(VideoSourceRecord, mission.video_source_id)
        telemetry = await session.get(TelemetrySourceRecord, mission.telemetry_source_id)
        try:
            recording = await self._recording(video, telemetry)
            if recording:
                await lock_recording(session, "drone:" + mission.drone_id)
                active = await session.scalar(select(MissionRecord.id).where(
                    MissionRecord.drone_id == mission.drone_id,
                    MissionRecord.status.in_(("pending", "starting", "running")),
                ).limit(1))
                if active:
                    raise MissionError(f"drone already has active mission {active}", 409, "drone_mission_active")
                await self._reserve_recording(session, mission, recording, {}, scheduled=True)
        except MissionError as exc:
            mission.status = "skipped"
            mission.reason_code = exc.code
            mission.error_message = exc.detail
            session.add(mission)
            await session.flush()
            return 1
        if recording:
            await self._launch_new_mission(session, mission, recording)
        else:
            session.add(mission)
            await session.flush()
            await self._start_mission(session, mission)
        return 1

    # -- Internal implementation ---------------------------------------

    async def _start_mission(self, session: AsyncSession, mission: MissionRecord) -> None:
        try:
            active = (
                await session.execute(
                    select(MissionRecord).where(
                        MissionRecord.drone_id == mission.drone_id,
                        MissionRecord.id != mission.id,
                        MissionRecord.status.in_(("pending", "starting", "running")),
                    )
                )
            ).scalars().first()
            if active is not None:
                mission.status = "failed"
                mission.reason_code = "drone_mission_active"
                mission.error_message = f"drone already has active mission {active.id}"
                return
            if mission.superseded_at:
                raise MissionError("recording Mission has been superseded", 409, "recording_superseded")
            params = await self._runtime_params(session, mission)
            if params.get("recording") and not recording_files_unchanged(params["recording"]):
                raise MissionError("recording files changed since Mission reservation", code="recording_preflight_failed")
            runtime = await self._pipeline.start(**params)
            mission.context_snapshot = {
                **mission.context_snapshot,
                "frame_stride": runtime.get(
                    "frame_stride", DEFAULT_FRAME_STRIDE
                ),
            }
            mission.pipeline_id = runtime["pipeline_id"]
            mission.actual_start_at = _now()
            if runtime.get("status") == "running":
                mission.status = "running"
                mission.error_message = None
            else:
                mission.status = "failed"
                mission.reason_code = "pipeline_start_failed"
                mission.error_message = runtime.get("error_message") or "pipeline did not enter running state"
            record = (
                await session.execute(
                    select(PipelineRecord).where(PipelineRecord.mission_id == mission.id)
                )
            ).scalar_one_or_none()
            if record is None:
                record = PipelineRecord(id=runtime["pipeline_id"], mission_id=mission.id)
                session.add(record)
            else:
                # A Mission remains one business Pipeline; after process recovery
                # its runtime identifier and observed details are replaced in place.
                record.id = runtime["pipeline_id"]
            record.desired_status = "running"
            record.observed_status = runtime.get("status", "unknown")
            record.topic_name = runtime.get("topic_name", "")
            record.camera_id = runtime.get("camera_id")
            record.video_port = runtime.get("video_port")
            record.started_at = mission.actual_start_at
            record.stopped_at = None
            record.error_message = runtime.get("error_message") or None
        except Exception as exc:
            mission.status = "failed"
            mission.reason_code = "pipeline_start_failed"
            mission.error_message = str(exc)[:1000]

    async def _runtime_params(self, session: AsyncSession, mission: MissionRecord) -> dict:
        legacy = mission.context_snapshot.get("legacy_source")
        if legacy:
            raise MissionError("legacy source missions are retired; bind a SourceProfile", code="legacy_source_retired")
        recording = mission.context_snapshot.get("recording")
        video = await session.get(VideoSourceRecord, mission.video_source_id) if mission.video_source_id else None
        telemetry = await session.get(TelemetrySourceRecord, mission.telemetry_source_id) if mission.telemetry_source_id else None
        if not recording and video is not None and video.mode == "local":
            raise MissionError("offline Mission has no frozen recording clock", code="recording_preflight_failed")
        if not recording and (video is None or telemetry is None):
            raise MissionError("mission source snapshot cannot be resolved", code="source_missing")
        source_profile_id = mission.context_snapshot.get("source_profile_id") or (video.profile_id if video else None)
        if recording:
            telemetry_params = {
                "video_src": recording["video"]["path"],
                "telemetry_source": recording["telemetry_source"],
                "telemetry_file_path": recording["telemetry"]["path"] if recording["telemetry"] else None,
                "telemetry_time_offset_sec": recording["telemetry_time_offset_sec"],
                "telemetry_sync_tolerance_sec": recording["telemetry_sync_tolerance_sec"],
                "telemetry_camera_lens_policy": recording["telemetry_camera_lens_policy"],
                "recording": recording,
            }
        else:
            telemetry_params = {
                "video_src": video.location,
                "telemetry_source": telemetry.source_type,
                "telemetry_file_path": telemetry.location if telemetry.mode == "local" else None,
                "telemetry_time_offset_sec": (telemetry.config or {}).get("time_offset_sec", 0.0),
                "telemetry_sync_tolerance_sec": (telemetry.config or {}).get("sync_tolerance_sec", 0.5),
                "telemetry_camera_lens_policy": (telemetry.config or {}).get("camera_lens_policy", "standard_wide_1x"),
            }
        snapshot = mission.context_snapshot
        features = snapshot.get("detection_features")
        if features is None:
            # Older Mission records carry their map and rule selection in the snapshot.
            features = settings.detection_features()
            features["road"] |= bool(snapshot.get("road_context") or (snapshot.get("road_context_selection") or {}).get("map_version_id"))
            features["enforcement"] |= bool((snapshot.get("enforcement_snapshot") or {}).get("rules"))
        context = None
        if features["road"] and settings.road_features_enabled and mission.road_data_version and mission.road_data_version != "unverified":
            try:
                selection = mission.context_snapshot.get("road_context_selection") or {}
                context = await self._road_context.get(
                    mission.inter_id,
                    mission.road_data_version,
                    selection.get("map_version_id"),
                )
            except LookupError:
                context = None
        runtime_map_bundle = (
            context.runtime_map_bundle
            if context is not None
            and context.map_status == "lane_verified"
            and context.runtime_map_bundle
            else None
        )
        enforcement_snapshot = snapshot.get("enforcement_snapshot") if features["enforcement"] else None
        if features["enforcement"] and enforcement_snapshot is None:
            enforcement_result = await session.execute(
                select(EnforcementRule, EnforcementZone)
                .join(EnforcementZone, EnforcementRule.zone_id == EnforcementZone.id)
                .where(EnforcementRule.status == "candidate", EnforcementZone.status == "candidate")
            )
            rows = enforcement_result.all() if hasattr(enforcement_result, "all") else []
            zones = {}
            rules = []
            for rule, zone in rows:
                zones[zone.id] = {
                    "id": zone.id, "version": f"candidate-r{zone.revision}",
                    "geometry": zone.geometry, "coordinate_system": zone.coordinate_system,
                }
                rules.append({
                    "id": rule.id, "version": f"candidate-r{rule.revision}", "zone_id": zone.id,
                    "clue_type": rule.clue_type, "definition": rule.definition,
                })
            enforcement_snapshot = {"zones": list(zones.values()), "rules": rules}
        mission.context_snapshot = {
            **mission.context_snapshot,
            "detection_features": features,
            **(
                {
                    "road_context": {
                        "inter_id": context.inter_id,
                        "road_data_version": context.road_data_version,
                        "checksum": context.checksum,
                        "quality_status": context.quality_status,
                        "map_version_id": context.map_version_id,
                        "runtime_status": "complete" if runtime_map_bundle else "unverified",
                    }
                }
                if context is not None
                else {}
            ),
            "source_profile_id": source_profile_id,
            "enforcement_snapshot": enforcement_snapshot,
        }
        return {
            "drone_id": mission.drone_id, "intersection_id": mission.inter_id,
            **telemetry_params,
            "mission_id": mission.id,
            "source_profile_id": source_profile_id,
            "inter_id": mission.inter_id,
            "road_data_version": (
                context.road_data_version if runtime_map_bundle else mission.road_data_version
            ),
            "road_context_status": "complete" if runtime_map_bundle else "missing",
            "quality_status": context.quality_status if runtime_map_bundle else "degraded",
            "detection_features": features,
            "runtime_map_bundle": runtime_map_bundle,
            "enforcement_snapshot": enforcement_snapshot,
            "tracking_profile": mission.context_snapshot.get(
                "tracking_profile", "hover_cruise_v1"
            ),
            "frame_stride": mission.context_snapshot.get("frame_stride"),
        }

    async def _validate_plan(self, session: AsyncSession, plan: FlightPlanRecord) -> None:
        drone = await session.get(DroneRecord, plan.drone_id)
        video = await session.get(VideoSourceRecord, plan.video_source_id)
        telemetry = await session.get(TelemetrySourceRecord, plan.telemetry_source_id)
        if not drone or not drone.enabled:
            raise MissionError("drone is missing or disabled", code="drone_disabled")
        if not video or not telemetry or not video.enabled or not telemetry.enabled:
            raise MissionError("source profile is missing or disabled", code="source_profile_invalid")
        if video.validation_status not in {"valid", "degraded"} or telemetry.validation_status not in {"valid", "degraded"}:
            raise MissionError("source profile must be validated before enable", code="source_profile_unverified")
        # Road context is optional enrichment. A missing or incompatible map may
        # degrade road analytics but must never prevent image trajectory output.

    async def _reject_overlap(self, session: AsyncSession, plan: FlightPlanRecord) -> None:
        start = _now() - timedelta(days=1)
        end = start + timedelta(days=91)
        own = schedule_occurrences(plan.schedule, plan.timezone, start, end, 500)
        peers = (
            await session.execute(
                select(FlightPlanRecord).where(
                    FlightPlanRecord.id != plan.id,
                    FlightPlanRecord.drone_id == plan.drone_id,
                    FlightPlanRecord.state == "enabled",
                )
            )
        ).scalars().all()
        for peer in peers:
            for left in own:
                for right in schedule_occurrences(peer.schedule, peer.timezone, start, end, 500):
                    if left.start_at < right.end_at and right.start_at < left.end_at:
                        raise MissionError(
                            f"flight plan overlaps {peer.id} at {left.start_at.isoformat()}",
                            409, "flight_plan_overlap",
                        )

    async def _pair(
        self, session: AsyncSession, profile_id: str
    ) -> tuple[VideoSourceRecord, TelemetrySourceRecord] | None:
        video = (
            await session.execute(select(VideoSourceRecord).where(VideoSourceRecord.profile_id == profile_id))
        ).scalar_one_or_none()
        telemetry = (
            await session.execute(select(TelemetrySourceRecord).where(TelemetrySourceRecord.profile_id == profile_id))
        ).scalar_one_or_none()
        return (video, telemetry) if video and telemetry else None

    def _apply_validation(self, video: VideoSourceRecord, telemetry: TelemetrySourceRecord) -> None:
        status, code = self._validator.validate(video, telemetry)
        checked = _now()
        video.validation_status = telemetry.validation_status = status
        video.validation_error_code = telemetry.validation_error_code = code
        video.validated_at = telemetry.validated_at = checked

    @staticmethod
    def _telemetry_config(source) -> dict:
        return {
            "time_offset_sec": source.time_offset_sec if source.time_offset_sec is not None else 0.0,
            "sync_tolerance_sec": source.sync_tolerance_sec if source.sync_tolerance_sec is not None else 0.5,
            "camera_lens_policy": source.camera_lens_policy or "standard_wide_1x",
        }

    async def _occurrence_mission(
        self, session: AsyncSession, plan_id: str, start_at: datetime
    ) -> MissionRecord | None:
        return (
            await session.execute(
                select(MissionRecord).where(
                    MissionRecord.flight_plan_id == plan_id,
                    MissionRecord.scheduled_start_at == start_at,
                )
            )
        ).scalar_one_or_none()

    def _mission_from_plan(
        self, plan: FlightPlanRecord, occurrence: Occurrence, status: str, reason: str | None = None
    ) -> MissionRecord:
        return MissionRecord(
            id=_id("MSN"), name=plan.name, flight_plan_id=plan.id, trigger_type="scheduled",
            drone_id=plan.drone_id, video_source_id=plan.video_source_id,
            telemetry_source_id=plan.telemetry_source_id, inter_id=plan.inter_id,
            road_data_version=plan.road_data_version, scheduled_start_at=occurrence.start_at,
            scheduled_end_at=occurrence.end_at, status=status, reason_code=reason,
            context_snapshot={
                "detection_features": settings.detection_features(),
                "flight_plan_revision": plan.revision,
                "ai_mode": plan.ai_mode,
                "tracking_profile": plan.tracking_profile,
                "tracking_profile_selection_reason": "flight_plan_persisted",
            },
        )

    async def _sync_pipeline_stop(
        self,
        session: AsyncSession,
        mission: MissionRecord,
        observed: str,
        *,
        error_message: str | None = None,
    ) -> None:
        if not mission.pipeline_id:
            return
        record = await session.get(PipelineRecord, mission.pipeline_id)
        if record:
            record.desired_status = "stopped"
            record.observed_status = observed
            record.stopped_at = mission.actual_end_at or _now()
            if error_message is not None:
                record.error_message = error_message

    @staticmethod
    def _check_revision(actual: int, expected: int) -> None:
        if actual != expected:
            raise MissionError("revision conflict", 409, "revision_conflict")

    @staticmethod
    def _drone_dict(row: DroneRecord) -> dict:
        return {
            "id": row.id, "name": row.name, "model": row.model,
            "serial_number_masked": f"***{row.serial_number[-4:]}" if row.serial_number else None,
            "enabled": row.enabled, "default_inter_id": row.default_inter_id,
            "default_video_source_id": row.default_video_source_id,
            "default_telemetry_source_id": row.default_telemetry_source_id,
            "revision": row.revision, "created_at": row.created_at, "updated_at": row.updated_at,
        }

    @staticmethod
    def _source_dict(video: VideoSourceRecord, telemetry: TelemetrySourceRecord) -> dict:
        status = "invalid" if "invalid" in {video.validation_status, telemetry.validation_status} else (
            "degraded" if "degraded" in {video.validation_status, telemetry.validation_status} else video.validation_status
        )
        return {
            "profile_id": video.profile_id, "drone_id": video.drone_id, "mode": video.mode,
            "display_name": Path(video.location).stem,
            "enabled": video.enabled and telemetry.enabled, "validation_status": status,
            "validated_at": video.validated_at,
            "validation_error_code": video.validation_error_code or telemetry.validation_error_code,
            "revision": max(video.revision, telemetry.revision),
            "video": {
                "id": video.id, "source_type": video.source_type,
                "location_hint": _masked_location(video.location),
                "credential_ref_present": bool(video.credential_ref),
            },
            "telemetry": {
                "id": telemetry.id, "source_type": telemetry.source_type,
                "location_hint": _masked_location(telemetry.location),
                "credential_ref_present": bool(telemetry.credential_ref),
                "time_offset_sec": (telemetry.config or {}).get("time_offset_sec", 0.0),
                "sync_tolerance_sec": (telemetry.config or {}).get("sync_tolerance_sec", 0.5),
                "camera_lens_policy": (telemetry.config or {}).get(
                    "camera_lens_policy", "standard_wide_1x"
                ),
            },
        }

    @staticmethod
    def _plan_dict(row: FlightPlanRecord) -> dict:
        return {
            "id": row.id, "name": row.name, "drone_id": row.drone_id,
            "source_profile": {"video_source_id": row.video_source_id, "telemetry_source_id": row.telemetry_source_id},
            "inter_id": row.inter_id, "road_data_version": row.road_data_version,
            "ai_mode": row.ai_mode, "schedule": row.schedule, "timezone": row.timezone,
            "tracking_profile": row.tracking_profile,
            "state": row.state, "revision": row.revision,
            "created_at": row.created_at, "updated_at": row.updated_at,
        }

    async def _mission_dict(self, session: AsyncSession, row: MissionRecord) -> dict:
        pipeline = await session.get(PipelineRecord, row.pipeline_id) if row.pipeline_id else None
        runtime = self._pipeline.get(row.pipeline_id) if row.pipeline_id else None
        video_stream_url = (runtime or {}).get("video_stream_url")
        if not video_stream_url and pipeline and pipeline.video_port:
            video_stream_url = detector_video_stream_url(pipeline.video_port)
        capabilities, capability_reasons = capability_report_from_runtime_quality(
            pipeline.runtime_quality if pipeline else None
        )
        return {
            "id": row.id, "name": row.name, "flight_plan_id": row.flight_plan_id,
            "parent_mission_id": row.parent_mission_id, "retry_index": row.retry_index,
            "trigger_type": row.trigger_type, "drone_id": row.drone_id,
            "inter_id": row.inter_id, "road_data_version": row.road_data_version,
            "scheduled_start_at": row.scheduled_start_at, "scheduled_end_at": row.scheduled_end_at,
            "actual_start_at": row.actual_start_at, "actual_end_at": row.actual_end_at,
            "superseded_at": row.superseded_at,
            "status": row.status, "reason_code": row.reason_code,
            "error_message": row.error_message, "pipeline_id": row.pipeline_id,
            "pipeline": {
                "id": pipeline.id, "desired_status": pipeline.desired_status,
                "observed_status": pipeline.observed_status, "topic_name": pipeline.topic_name,
                "camera_id": pipeline.camera_id, "video_port": pipeline.video_port,
                "video_stream_url": video_stream_url,
                "error_message": pipeline.error_message,
                "flight_phase": pipeline.flight_phase,
                "tracking_quality": pipeline.tracking_quality,
                "formal_analytics_eligible": pipeline.formal_analytics_eligible,
                "runtime_quality": pipeline.runtime_quality,
                "capabilities": capabilities,
                "capability_reasons": capability_reasons,
                "tracking_profile": row.context_snapshot.get("tracking_profile"),
                "tracking_profile_selection_reason": row.context_snapshot.get(
                    "tracking_profile_selection_reason"
                ),
            } if pipeline else None,
            "context_snapshot": row.context_snapshot,
            "created_at": row.created_at, "updated_at": row.updated_at,
        }
