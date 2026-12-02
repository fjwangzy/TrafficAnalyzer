"""Preflight and freeze the identity and clock of an offline recording."""

import hashlib
import json
import math
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from services.SrtTelemetryParser import SrtTelemetryParser
from services.TelemetryFileReader import TelemetryFileReader


def _stat_signature(stat):
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def file_identity(path: Path) -> dict:
    with path.open("rb") as handle:
        before = _stat_signature(os.fstat(handle.fileno()))
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if before != _stat_signature(path.stat()) or before != _stat_signature(os.fstat(handle.fileno())):
            raise ValueError("recording file changed during preflight")
    return {"path": str(path), "stat": before, "sha256": digest}


def recording_files_unchanged(recording: dict) -> bool:
    try:
        return all(
            _stat_signature(Path(asset["path"]).stat()) == asset["stat"]
            for asset in (recording["video"], recording.get("telemetry"))
            if asset is not None
        )
    except OSError:
        return False


def _metadata_origin(video: Path) -> datetime | None:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(video)],
            check=True, capture_output=True, timeout=15,
        )
        tags = json.loads(result.stdout).get("format", {}).get("tags", {})
        # QuickTime's recording-date tag has explicit capture semantics. Generic
        # container creation_time can be the time of a transcode.
        raw = tags.get("com.apple.quicktime.creationdate")
        if raw:
            value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if value.utcoffset() is not None:
                return value.astimezone(UTC)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return None


def _telemetry_origin(reader, offset: float) -> datetime | None:
    origin = None
    previous = None
    for record in reader.records:
        if not record.get("recorded_at"):
            continue
        recorded = datetime.fromisoformat(record["recorded_at"])
        media = float(record["timestamp"])
        if recorded.utcoffset() is None or not math.isfinite(media):
            raise ValueError("recording telemetry clock is invalid")
        if previous is not None:
            backwards = recorded < previous[1]
            # DJI SRT can reset the fractional part within the same second.
            # Subtitle media time remains ordered through these resets.
            fraction_reset = isinstance(reader, SrtTelemetryParser) and (
                recorded.replace(microsecond=0) == previous[1].replace(microsecond=0)
            )
            if media < previous[0] or (backwards and not fraction_reset):
                raise ValueError("recording telemetry clock runs backwards")
        anchor = recorded - timedelta(seconds=media - offset)
        if origin is None:
            origin = anchor
        elif abs((anchor - origin).total_seconds()) > (
            1.0 if isinstance(reader, SrtTelemetryParser) else 0.25
        ):
            raise ValueError("recording telemetry calendar time disagrees with media time")
        previous = media, recorded
    return origin


def inspect_recording(video: Path, telemetry: Path | None, source: str | None, offset: float) -> dict:
    import cv2

    video_identity = file_identity(video)
    telemetry_identity = file_identity(telemetry) if telemetry else None
    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened() or not capture.read()[0]:
            raise ValueError("recording video cannot be decoded")
    finally:
        capture.release()

    origin = None
    if telemetry:
        reader = SrtTelemetryParser(str(telemetry)) if source == "srt" else TelemetryFileReader(str(telemetry))
        if not reader.is_connected:
            raise ValueError("recording telemetry contains no readable records")
        origin = _telemetry_origin(reader, offset)
    basis = source if origin is not None else "video_metadata"
    origin = origin or _metadata_origin(video)
    if origin is None:
        raise ValueError("recording has no trustworthy capture time and timezone")
    recording = {
        "video": video_identity,
        "telemetry": telemetry_identity,
        "capture_origin_utc": origin.astimezone(UTC).isoformat(),
        "time_source": basis,
        "telemetry_source": source,
        "telemetry_time_offset_sec": offset,
    }
    if not recording_files_unchanged(recording):
        raise ValueError("recording files changed during preflight")
    return recording
