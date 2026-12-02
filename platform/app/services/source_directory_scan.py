"""Discover and register local replay sources without starting detection."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.mission import DroneRecord, IntersectionProject, RoadContextSnapshot, TelemetrySourceRecord, VideoSourceRecord
from app.services.intersection_video_discovery import HoverIntersectionDiscovery
from services.SrtTelemetryParser import SrtTelemetryParser
from services.TelemetryFileReader import TelemetryFileReader

logger = logging.getLogger(__name__)
_TELEMETRY_SUFFIXES = {".srt", ".json", ".txt"}
_SCAN_KEY = "directory_scan"
_ROAD_SEPARATOR = re.compile(r"[×/·、\-—–]|(?<=[路街道])\s*[与和]\s*")


def _normalized(value: str) -> str:
    value = _ROAD_SEPARATOR.sub("", unicodedata.normalize("NFKC", value).casefold())
    return re.sub(r"[\W_]+|路口|交叉口", "", value)


def _stable_id(prefix: str, key: str) -> str:
    return prefix + hashlib.sha256(key.encode()).hexdigest()[:24].upper()


@dataclass(frozen=True)
class _Video:
    path: Path
    relative_path: Path
    telemetry: Path | None
    telemetry_error: str | None


def _inventory(roots: tuple[Path, ...]) -> list[_Video]:
    videos = {}
    sidecars = defaultdict(list)
    video_counts = defaultdict(int)

    def unreadable(error: OSError) -> None:
        logger.warning("Video directory scan could not read a directory: %s", error)
        raise error

    available_roots = {root for root in roots if root.is_dir()}
    if not available_roots:
        raise FileNotFoundError("No configured video directory is available")
    for root in sorted(available_roots, key=lambda path: (len(path.parts), path)):
        for directory, folders, files in os.walk(root, onerror=unreadable):
            folders[:] = sorted(name for name in folders if not name.startswith("."))
            for name in sorted(files):
                path = Path(directory) / name
                suffix = path.suffix.lower()
                if name.startswith(".") or suffix not in _TELEMETRY_SUFFIXES | {".mp4"}:
                    continue
                if path.is_symlink() or not path.is_file():
                    continue
                if suffix == ".mp4" and path not in videos:
                    videos[path] = path.relative_to(root)
                    video_counts[path.parent] += 1
                elif suffix != ".mp4" and path not in sidecars[path.parent]:
                    sidecars[path.parent].append(path)

    result = []
    for path, relative in sorted(videos.items()):
        stem = unicodedata.normalize("NFC", path.stem).casefold()
        directories = (path.parent, path.parent / "srt", path.parent / "telemetry")
        candidates = [sidecar for directory in directories for sidecar in sidecars.get(directory, ())]
        matches = [sidecar for sidecar in candidates if unicodedata.normalize("NFC", sidecar.stem).casefold() in {stem, stem + ".mp4"}]
        if not matches and video_counts[path.parent] == 1:
            matches = [sidecar for sidecar in candidates if sidecar.parent == path.parent and sidecar.name.casefold() == "telemetry.srt"]
        # DJI SRT is tied directly to the recording timeline when both formats exist.
        matches = [sidecar for sidecar in matches if sidecar.suffix.lower() == ".srt"] or matches
        result.append(_Video(path, relative, matches[0] if len(matches) == 1 else None,
                             "scan_telemetry_ambiguous" if len(matches) > 1 else None))
    return result


def _telemetry(video: _Video, validator) -> tuple[tuple[dict, ...], str | None]:
    try:
        validator.resolve_local(str(video.path), ".mp4")
    except (OSError, RuntimeError, ValueError):
        return (), "scan_video_unreadable"
    if video.telemetry is None:
        return (), video.telemetry_error or "scan_telemetry_missing"
    try:
        path = validator.resolve_local(str(video.telemetry), tuple(sorted(_TELEMETRY_SUFFIXES)))
        reader = SrtTelemetryParser if path.suffix.lower() == ".srt" else TelemetryFileReader
        if reader is TelemetryFileReader:
            validator.validate_dji_json(path)
        records = reader(str(path)).records
        if records and all(math.isfinite(row["timestamp"]) and 0 <= row["timestamp"] <= 86400 for row in records):
            return records, None
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        logger.warning("Could not parse telemetry for video %s", video.path.name)
    return (), "scan_telemetry_invalid"


def _match(video: _Video, records: tuple[dict, ...], intersections: dict) -> tuple[str | None, str | None]:
    parts = video.relative_path.with_suffix("").parts
    labels = [_normalized(part) for part in parts]
    named = {
        inter_id for inter_id, candidate in intersections.items()
        if any(alias in label for alias in candidate["aliases"] for label in labels)
        or any(re.search(rf"(?<![a-z0-9]){re.escape(inter_id.casefold())}(?![a-z0-9])", part.casefold()) for part in parts)
    }
    candidates = [candidate for candidate in intersections.values() if candidate.get("center_gcj02")]
    analysis = HoverIntersectionDiscovery().discover(records, candidates) if records and candidates else {}
    positioned = {
        segment["candidates"][0]["inter_id"] for segment in analysis.get("hover_segments", [])
        if segment["confidence"] == "auto_high_confidence"
    }
    if len(positioned) > 1 or (positioned and named and not positioned <= named):
        return None, None
    if positioned:
        return next(iter(positioned)), "telemetry_hover"
    if len(named) == 1:
        return next(iter(named)), "video_name"
    return None, None


async def _intersections(session: AsyncSession) -> dict:
    result = {}

    def add(inter_id, name=None, center=None):
        candidate = result.setdefault(inter_id, {"inter_id": inter_id, "name": inter_id, "aliases": set()})
        if name and candidate["name"] == inter_id:
            candidate["name"] = name
        if (not candidate.get("center_gcj02") and isinstance(center, list) and len(center) >= 2
                and all(isinstance(value, (float, int)) and math.isfinite(value) for value in center[:2])
                and -180 <= center[0] <= 180 and -90 <= center[1] <= 90):
            candidate["center_gcj02"] = center[:2]
        if name and name != inter_id:
            roads = _ROAD_SEPARATOR.split(unicodedata.normalize("NFKC", name))
            aliases = [_normalized(name)]
            if len(roads) == 2:
                aliases.append("".join(_normalized(road) for road in reversed(roads)))
            candidate["aliases"].update(alias for alias in aliases if len(alias) >= 4)

    for row in await session.scalars(select(IntersectionProject).where(IntersectionProject.inter_id.is_not(None), IntersectionProject.stage != "retired")):
        add(row.inter_id, row.name, row.center_gcj02)
    for row in await session.scalars(select(RoadContextSnapshot).order_by(RoadContextSnapshot.created_at.desc(), RoadContextSnapshot.id.desc())):
        intersection = (row.payload or {}).get("intersection") or {}
        add(row.inter_id, intersection.get("name"), intersection.get("center_gcj02"))
    for inter_id in await session.scalars(select(DroneRecord.default_inter_id).where(DroneRecord.default_inter_id.is_not(None)).distinct()):
        add(inter_id)
    return result


async def scan_source_directory(sessions: async_sessionmaker[AsyncSession], validator) -> dict:
    """Scan outside the database transaction, then persist the batch atomically."""
    async with sessions() as session:
        intersections = await _intersections(session)
        known = {path for path, pair in (await _existing(session, validator)).items() if not _retryable(pair)}
    videos = await asyncio.to_thread(_inventory, validator.roots)
    prepared = []
    for video in videos:
        if video.path in known:
            continue
        records, error = await asyncio.to_thread(_telemetry, video, validator)
        inter_id, match_method = await asyncio.to_thread(_match, video, records, intersections)
        prepared.append((video, inter_id, match_method, error or (None if inter_id else "scan_intersection_unmatched")))

    items = []
    async with sessions() as session, session.begin():
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('uav_source_directory_scan'))"))
        current = await _existing(session, validator)
        drones = {row.id: row for row in await session.scalars(select(DroneRecord).order_by(DroneRecord.id))}
        replay_ids = {video.drone_id for video, _ in current.values()}
        live_ids = set(await session.scalars(select(VideoSourceRecord.drone_id).where(VideoSourceRecord.mode == "realtime")))
        for video, inter_id, match_method, error in prepared:
            pair = current.get(video.path)
            if pair and not _retryable(pair):
                continue
            telemetry_location = str(video.telemetry) if video.telemetry else ""
            if (pair and error == _scan_error(pair) and pair[0].drone_id in drones
                    and inter_id == drones[pair[0].drone_id].default_inter_id
                    and telemetry_location == pair[1].location):
                items.append(_item(video, pair[0].profile_id, inter_id, intersections, error, "pending"))
                continue
            fallback_id = _stable_id("UAV-SCAN-", inter_id or "")
            eligible = [row for row in drones.values() if inter_id and row.default_inter_id == inter_id
                        and row.enabled and row.id in replay_ids and row.id not in live_ids]
            drone = drones.get(fallback_id) or (eligible[0] if eligible else None)
            if drone is None:
                name = intersections[inter_id]["name"] if inter_id else "待关联路口"
                drone = DroneRecord(id=fallback_id, name=f"回放无人机 · {name}"[:160], default_inter_id=inter_id)
                drones[drone.id] = drone
                session.add(drone)
            if pair:
                video_row, telemetry = pair
            else:
                profile_id = _stable_id("SRC-SCAN-", str(video.path))
                video_row = VideoSourceRecord(id=_stable_id("VID-", profile_id), profile_id=profile_id,
                                              mode="local", source_type="mp4", location=str(video.path))
                telemetry = TelemetrySourceRecord(id=_stable_id("TEL-", profile_id), profile_id=profile_id, mode="local")
                session.add_all([video_row, telemetry])
            video_row.drone_id = telemetry.drone_id = drone.id
            telemetry.source_type = "srt" if video.telemetry and video.telemetry.suffix.lower() == ".srt" else "file"
            telemetry.location = telemetry_location
            telemetry.config = {"time_offset_sec": 0.0, _SCAN_KEY: {"error": error, "match_method": match_method}}
            video_row.enabled = telemetry.enabled = not error
            video_row.validation_status = telemetry.validation_status = "invalid" if error else "valid"
            video_row.validation_error_code = telemetry.validation_error_code = error
            video_row.validated_at = telemetry.validated_at = datetime.now(UTC)
            if not error and drone.id == fallback_id and not drone.default_video_source_id:
                drone.default_video_source_id = video_row.id
                drone.default_telemetry_source_id = telemetry.id
            items.append(_item(video, video_row.profile_id, inter_id, intersections, error, "updated" if pair else "registered"))

    return {"scanned": len(videos), "registered": sum(item["action"] == "registered" for item in items),
            "updated": sum(item["action"] == "updated" for item in items),
            "unchanged": len(videos) - sum(item["action"] != "pending" for item in items),
            "pending": sum(bool(item["reason_code"]) for item in items), "items": items}


async def _existing(session: AsyncSession, validator) -> dict:
    result = {}
    rows = await session.execute(select(VideoSourceRecord, TelemetrySourceRecord).outerjoin(
        TelemetrySourceRecord, TelemetrySourceRecord.profile_id == VideoSourceRecord.profile_id,
    ).where(VideoSourceRecord.mode == "local").order_by(VideoSourceRecord.id))
    for video, telemetry in rows:
        try:
            path = validator.local_path(video.location)
        except (OSError, RuntimeError, ValueError):
            continue
        pair = (video, telemetry)
        if path not in result or _retryable(result[path]):
            result[path] = pair
    return result


def _scan_error(pair) -> str | None:
    return ((pair[1].config or {}).get(_SCAN_KEY) or {}).get("error") if pair[1] else None


def _retryable(pair) -> bool:
    return bool(_scan_error(pair) and pair[0].revision == pair[1].revision == 1)


def _item(video, profile_id, inter_id, intersections, error, action) -> dict:
    return {"file_name": video.path.name, "profile_id": profile_id, "inter_id": inter_id,
            "intersection_name": intersections.get(inter_id, {}).get("name", inter_id),
            "action": action, "reason_code": error}
