import asyncio
import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.database import Base, engine
from app.models.mission import DroneRecord, IntersectionProject, RoadContextSnapshot, TelemetrySourceRecord, VideoSourceRecord
from app.models.user import User
from app.services.mission_orchestrator import SourceValidator
from app.services.source_directory_scan import _inventory, _match, scan_source_directory
from utils_local.coordinates import wgs84_to_gcj02


def test_scan_pairs_sidecars_and_rejects_symlinks_and_ambiguous_files(tmp_path):
    root = tmp_path / "videos"
    sidecars = root / "srt"
    sidecars.mkdir(parents=True)
    (root / "临港路.MP4").touch()
    (sidecars / "临港路.srt").touch()
    (sidecars / "临港路.json").touch()
    (root / "未识别.mp4").touch()
    outside = tmp_path / "outside.mp4"
    outside.touch()
    (root / "link.mp4").symlink_to(outside)
    (root / "临港路.srt").symlink_to(outside)

    videos = {item.path.name: item for item in _inventory((root, sidecars))}
    assert set(videos) == {"临港路.MP4", "未识别.mp4"}
    assert videos["临港路.MP4"].telemetry == sidecars / "临港路.srt"
    assert videos["未识别.mp4"].telemetry is None

    (root / "临港路.mp4.srt").touch()
    video = next(item for item in _inventory((root,)) if item.path.name == "临港路.MP4")
    assert video.telemetry_error == "scan_telemetry_ambiguous"


def test_scan_matches_known_intersections_and_rejects_conflicting_evidence(tmp_path):
    (tmp_path / "INT_camera_10-航拍.mp4").touch()
    (tmp_path / "无名称.mp4").touch()
    videos = {item.path.name: item for item in _inventory((tmp_path,))}
    intersections = {
        "INT_camera_1": {"inter_id": "INT_camera_1", "aliases": set(), "center_gcj02": wgs84_to_gcj02(117, 36.7)},
        "INT_camera_10": {"inter_id": "INT_camera_10", "aliases": set()},
    }
    hovering = tuple({"timestamp": second, "longitude": 117.0, "latitude": 36.7, "gimbal_pitch": -90.0}
                     for second in range(20))
    assert _match(videos["INT_camera_10-航拍.mp4"], (), intersections) == ("INT_camera_10", "video_name")
    assert _match(videos["无名称.mp4"], hovering, intersections) == ("INT_camera_1", "telemetry_hover")
    assert _match(videos["INT_camera_10-航拍.mp4"], hovering, intersections) == (None, None)


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.environ.get("RUN_PG_INTEGRATION") != "1" or os.environ.get("DB_NAME") != "road9_source_scan_test",
    reason="requires a disposable local PostgreSQL database",
)
async def test_scan_persists_pairs_and_resolves_pending_without_duplicates(tmp_path, monkeypatch):
    schema = f"source_scan_{uuid.uuid4().hex}"
    tables = [model.__table__ for model in (User, DroneRecord, VideoSourceRecord, TelemetrySourceRecord, IntersectionProject, RoadContextSnapshot)]
    test_engine = engine.execution_options(schema_translate_map={None: schema})
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with test_engine.begin() as conn:
        await conn.execute(CreateSchema(schema))
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))

    try:
        monkeypatch.setenv("PIPELINE_PROJECT_ROOT", str(tmp_path))
        media = tmp_path / "assets"
        media.mkdir()
        existing = media / "既有.mp4"
        ready = media / "新泺大街与崇华路路口-早高峰.MP4"
        pending = media / "新泺大街与崇华路路口-晚高峰.mp4"
        for video in (existing, ready, pending):
            video.touch()
        _write_telemetry(ready)
        validator = SourceValidator(["assets"])
        async with sessions.begin() as session:
            session.add(DroneRecord(id="UAV-REPLAY", name="既有回放无人机", default_inter_id="SITE-1"))
            session.add(IntersectionProject(id="IPR-1", name="长江路 × 临港大道", inter_id="DIFFERENT-SITE"))
            session.add(IntersectionProject(id="IPR-2", name="崇华路—新泺大街", inter_id="SITE-1"))
            await session.flush()
            session.add(VideoSourceRecord(id="VID-OLD", profile_id="SRC-OLD", drone_id="UAV-REPLAY",
                                         mode="local", source_type="mp4", location="assets/既有.mp4"))

        first, second = await asyncio.gather(scan_source_directory(sessions, validator), scan_source_directory(sessions, validator))
        assert first["registered"] + second["registered"] == 2
        report = first if first["registered"] else second
        assert (report["scanned"], report["unchanged"], report["pending"]) == (3, 1, 1)
        assert str(tmp_path) not in json.dumps(report)
        pending_id = next(item["profile_id"] for item in report["items"] if item["file_name"] == pending.name)

        _write_telemetry(pending)
        complete = await scan_source_directory(sessions, validator)
        assert (complete["registered"], complete["updated"], complete["pending"]) == (0, 1, 0)
        assert complete["items"][0]["profile_id"] == pending_id
        assert complete["items"][0]["inter_id"] == "SITE-1"

        async with sessions() as session:
            pairs = (await session.execute(select(VideoSourceRecord, TelemetrySourceRecord).join(
                TelemetrySourceRecord, TelemetrySourceRecord.profile_id == VideoSourceRecord.profile_id,
            ))).all()
            assert {Path(video.location) for video, _ in pairs} == {ready, pending}
            assert all(video.enabled and telemetry.enabled and video.drone_id == telemetry.drone_id == "UAV-REPLAY"
                       for video, telemetry in pairs)

        repeated = await scan_source_directory(sessions, validator)
        assert (repeated["registered"], repeated["updated"], repeated["unchanged"]) == (0, 0, 3)
    finally:
        async with test_engine.begin() as conn:
            await conn.execute(DropSchema(schema, cascade=True))


def _write_telemetry(video):
    video.with_suffix(".json").write_text('[{"timestamp": 0, "latitude": 36.7, "longitude": 117.0}]')
