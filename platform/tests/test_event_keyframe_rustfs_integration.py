"""Opt-in acceptance against isolated local PostgreSQL and RustFS containers."""

import asyncio
import base64
import os
import subprocess
import sys
import uuid
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import cv2
import httpx
import numpy as np
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_maker
from app.main import app
from app.models.mission import DroneRecord, TelemetrySourceRecord
from app.models.replay_v2 import ReplayV2Mission
from app.models.survey import EvidenceItem
from app.services import event_keyframe_archive as archive
from app.services.event_center import EventCenter
from app.services.metric_store import MessageEnvelope, PostgresMetricStoreAdapter
from app.services.replay_v2_metric_store import ReplayV2MetricStoreAdapter
from app.services.routed_metric_store import RoutedMetricStore
from utils_local.event_evidence import save_conflict_evidence_files, save_event_evidence_files
from utils_local.message_identity import seal_payload


@pytest.mark.asyncio
async def test_rustfs_keyframes_resume_with_same_evidence_ids(monkeypatch, tmp_path):
    if os.environ.get("RUN_RUSTFS_INTEGRATION") != "1":
        pytest.skip("requires the isolated RustFS acceptance environment")
    assert settings.db_port == 15432 and settings.db_host in {"127.0.0.1", "localhost"}
    assert settings.rustfs_endpoint == "http://127.0.0.1:19090"
    assert settings.rustfs_bucket == "traffic-event-keyframes-local"
    assert settings.rustfs_enabled

    monkeypatch.setattr(settings, "survey_storage_dir", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "survey_asset_roots", [str(tmp_path)])
    monkeypatch.setattr(archive, "_RETRY_SECONDS", 0.1)
    now = datetime.now(UTC)
    run_id = f"rustfs-test-{uuid.uuid4().hex}"
    profile_id = uuid.uuid4().hex
    jpeg_by_hash = {}
    (tmp_path / "event.srt").write_text(
        "1\n00:00:10,000 --> 00:00:10,040\nframe\n"
        "latitude: 36.70 longitude: 117.02 rel_alt: 100 "
        "gb_yaw: 0 gb_pitch: -90 gb_roll: 0 dzoom_ratio: 1\n",
        encoding="utf-8",
    )

    def frame():
        original, rendered = np.random.default_rng().integers(
            0, 256, size=(2, 60, 100, 3), dtype=np.uint8,
        )
        return SimpleNamespace(frame=original, frame_result=rendered)

    def evidence(files):
        for item in files:
            jpeg_by_hash[item["sha256"]] = (
                tmp_path / "storage" / item["storage_key"]
            ).read_bytes()
        return files

    conflict_files = evidence(save_conflict_evidence_files(frame(), storage_root=settings.survey_storage_dir))
    clue_files = evidence(save_event_evidence_files(
        frame(), ("enforcement_original_frame", "enforcement_detector_frame"),
        storage_root=settings.survey_storage_dir,
    ))
    _, congestion_jpeg = cv2.imencode(".jpg", frame().frame)
    snapshot = {
        "event_snapshot_jpeg": base64.b64encode(congestion_jpeg.tobytes()).decode(),
        "event_snapshot_width": 100,
        "event_snapshot_height": 60,
    }

    async with async_session_maker() as session, session.begin():
        session.add(DroneRecord(id=profile_id, name="RustFS test drone"))
        await session.flush()
        session.add(TelemetrySourceRecord(
            id=profile_id, profile_id=profile_id, drone_id=profile_id,
            mode="local", source_type="srt", location="event.srt",
            validation_status="valid", config={"source_manifest": {"video_fps": 30}},
        ))
        session.add(ReplayV2Mission(
            id=run_id, inter_id="INT-RUSTFS-TEST", source_profile_id=profile_id,
            status="running", started_at=now, created_at=now, updated_at=now,
        ))

    live = PostgresMetricStoreAdapter(async_session_maker)
    replay = ReplayV2MetricStoreAdapter(async_session_maker)
    routed = RoutedMetricStore(replay, live, replay)

    async def publish(kind, topic, suffix, data, profile="live"):
        payload = seal_payload({
            "message_id": f"{run_id}-{suffix}",
            "msg_type": kind, "schema_version": f"{kind}/v1",
            "occurred_at": now.isoformat(), "produced_at": now.isoformat(),
            "source_system": "uav_traffic_analyzer_ai", "inter_id": "INT-RUSTFS-TEST",
            "storage_profile": profile, "source_time_raw": {"frame_timestamp_sec": 10.0},
            "data": {"source_profile_id": profile_id, **data},
        })
        store = routed.for_payload(payload)
        result = await store.persist(MessageEnvelope(deepcopy(payload), topic, 0, 1))
        repeat = await store.persist(MessageEnvelope(deepcopy(payload), topic, 0, 2))
        assert repeat.duplicate and repeat.fact_references == result.fact_references
        return result.fact_references

    def rustfs_container(action):
        subprocess.run(["docker", action, "traffic-rustfs-local"], check=True, capture_output=True)

    async def get_items(ids):
        async with async_session_maker() as session:
            return (await session.scalars(
                select(EvidenceItem).where(EvidenceItem.id.in_(ids))
            )).all()

    async def wait_for_count(ids, count):
        async with asyncio.timeout(20):
            while True:
                items = await get_items(ids)
                if sum(item.storage_backend == archive.ARCHIVED for item in items) == count:
                    return items
                await asyncio.sleep(0.1)

    worker = archive.EventKeyframeArchiveWorker(async_session_maker)
    monkeypatch.setattr(app.state, "event_center", EventCenter(async_session_maker), raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
        login = await api.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        api.cookies.clear()
        with monkeypatch.context() as patch:
            patch.setattr(settings, "rustfs_enabled", False)
            legacy_refs = await publish("uav_stats", "uav_statistics", "old-stat", snapshot)
        legacy_id = next(ref.partition(":")[2] for ref in legacy_refs if ref.startswith("uav_evidence_items:"))
        rustfs_container("stop")
        try:
            worker.start()
            live_conflict = await publish(
                "uav_conflict", "uav_conflicts", "live-conflict", {"evidence_files": conflict_files},
            )
            replay_conflict = await publish(
                "uav_conflict", "uav_conflicts", "replay-conflict",
                {"evidence_files": conflict_files, "mission_id": run_id, "offset_ms": 10000}, "replay_v2",
            )
            enforcement = await publish(
                "uav_enforcement_clue", "uav_enforcement_clues", "clue",
                {"evidence_files": clue_files, "source_event_id": run_id, "track_id": "7",
                 "vehicle_class": "truck", "clue_type": "truck_restriction"}, "replay_v2",
            )
            stats = await publish("uav_stats", "uav_statistics", "stat", snapshot)
            replay_stats = await publish("uav_stats", "uav_statistics", "replay-stat", {
                **snapshot, "mission_id": run_id,
            }, "replay_v2")
            refs = (*live_conflict, *replay_conflict, *enforcement, *stats, *replay_stats)
            ids = [ref.partition(":")[2] for ref in refs if ref.startswith("uav_evidence_items:")]
            items = await get_items(ids)
            assert len(items) == len(ids) == 8
            assert all(item.storage_backend == archive.PENDING for item in items)
            event_id = live_conflict[0].split(":")[1]
            detail_response = await api.get(f"/api/v1/events/{event_id}", headers=headers)
            assert detail_response.status_code == 200
            detail = detail_response.json()
            assert all(ref["archive_status"] == "pending" for ref in detail["evidence_refs"])
            for item in items:
                path = f"/api/v1/survey-evidence/{item.id}/content"
                assert (await api.get(path)).status_code == 401
                response = await api.get(path, headers=headers)
                assert response.status_code == 200
                assert response.headers["x-evidence-archive-status"] == "pending"
                assert response.content == (
                    tmp_path / "storage" / item.storage_key
                ).read_bytes()
        finally:
            await worker.stop()
            rustfs_container("start")

        # Keep one frame pending after its object fails read-back validation.
        target = next(item for item in items if item.kind == "enforcement_detector_frame")
        archive_item = archive._archive

        def partial_upload(item, storage):
            if item.id == target.id:
                archive.rustfs_client().put_object(
                    Bucket=settings.rustfs_bucket, Key=archive._object_key(item),
                    Body=b"!" * item.size_bytes,
                )
                archive.read_archived_keyframe(item)
            else:
                archive_item(item, storage)

        with monkeypatch.context() as patch:
            patch.setattr(archive, "_archive", partial_upload)
            worker = archive.EventKeyframeArchiveWorker(async_session_maker)
            worker.start()
            try:
                current = await wait_for_count(ids, 7)
                assert next(item for item in current if item.id == target.id).storage_backend == archive.PENDING
            finally:
                await worker.stop()

        # Resume the surviving row in a fresh Platform process using the same DB and files.
        with (tmp_path / "platform-restart.log").open("wb") as log:
            platform = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18083"],
                env={
                    **os.environ,
                    "APP_RUNTIME_PROFILE": "replay_v2",
                    "DB_AUTO_MIGRATE": "false",
                    "KAFKA_BOOTSTRAP": "127.0.0.1:1",
                    "SURVEY_STORAGE_DIR": settings.survey_storage_dir,
                },
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                archived = await wait_for_count(ids, 8)
            finally:
                platform.terminate()
                platform.wait(timeout=15)
        assert {item.id for item in archived} == set(ids)
        assert all(ref["archive_status"] == "archived" for ref in (
            await EventCenter(async_session_maker).get_event(event_id)
        )["evidence_refs"])
        for item in archived:
            expected = jpeg_by_hash.get(item.sha256, congestion_jpeg.tobytes())
            response = await api.get(f"/api/v1/survey-evidence/{item.id}/content", headers=headers)
            assert response.status_code == 200
            assert response.headers["x-evidence-archive-status"] == "archived"
            assert response.headers["x-evidence-integrity-status"] == "hash_verified"
            assert response.headers["x-content-sha256"] == item.sha256
            assert response.content == archive.read_archived_keyframe(item) == expected

        legacy = await api.get(f"/api/v1/survey-evidence/{legacy_id}/content", headers=headers)
        assert legacy.headers["x-evidence-archive-status"] == "local"
        assert legacy.content == congestion_jpeg.tobytes()

        original_id = next(ref["id"] for ref in detail["evidence_refs"] if ref["kind"] == "conflict_original_frame")
        original = next(item for item in archived if item.id == original_id)
        # Prove event survey reads RustFS even when the detector's local file is absent.
        (tmp_path / "storage" / original.storage_key).unlink()
        survey = await api.post(f"/api/v1/events/{event_id}/survey", headers=headers)
        assert survey.status_code == 201, survey.text
        linked_frame = await api.get(survey.json()["frame"]["image_url"], headers=headers)
        assert linked_frame.content == jpeg_by_hash[original.sha256]

        # The authenticated read must detect loss and corruption even with local bytes present.
        client = archive.rustfs_client()
        key = archive._object_key(target)
        path = f"/api/v1/survey-evidence/{target.id}/content"
        try:
            client.put_object(Bucket=settings.rustfs_bucket, Key=key, Body=b"!" * target.size_bytes)
            assert (await api.get(path, headers=headers)).status_code == 409
            client.delete_object(Bucket=settings.rustfs_bucket, Key=key)
            assert (await api.get(path, headers=headers)).status_code == 409
        finally:
            archive_item(target, archive.ContentAddressedStore(settings.survey_storage_dir))
