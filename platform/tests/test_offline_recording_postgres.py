"""Run against the disposable road9_i2_test database after explicit init-db."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core.database import async_session_maker
from app.models.mission import DroneRecord, MissionRecord
from app.models.replay_v2 import (
    ReplayV2InterEvaluation5MinMM, ReplayV2IntersectionMetric5Min, ReplayV2Mission,
    ReplayV2TrafficMetricSample,
)
from app.models.survey import AiEvent
from app.schemas.mission import MissionCreate
from app.services.metric_store import MessageEnvelope
from app.services.mission_orchestrator import MissionError, MissionOrchestrator, SourceValidator
from app.services.recording_history import apply_manifest, build_manifest
from app.services.replay_v2_metric_store import ReplayV2MetricStoreAdapter
from test_mission_postgres_integration import FakePipeline
from utils_local.replay_topics import build_replay_v2_topics


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PG_INTEGRATION") != "1" or os.environ.get("DB_NAME") != "road9_i2_test",
    reason="requires the disposable recording test database",
)
ROOT = Path(__file__).resolve().parents[2]
CLIP = ROOT / "test_videos/acceptance-20261004/xqh-first20s.mp4"
SRT = ROOT / "test_videos/inter_xqh/telemetry.srt"


class NoRoadContext:
    async def select_runtime(self, *args, **kwargs):
        return None


@pytest.mark.asyncio
@pytest.mark.skipif(not CLIP.is_file() or not SRT.is_file(), reason="requires real xqh replay fixture")
async def test_recording_replace_inhibits_late_writes(tmp_path):
    duplicate = tmp_path / "same-recording.mp4"
    duplicate.write_bytes(CLIP.read_bytes())
    bad_srt = tmp_path / "clockless.srt"
    bad_srt.write_text("no timestamp", encoding="utf-8")
    pipeline = FakePipeline()
    orchestrator = MissionOrchestrator(
        async_session_maker, pipeline, NoRoadContext(),
        source_validator=SourceValidator([str(tmp_path), str(ROOT / "test_videos")]),
    )
    marker = uuid4().hex[:8]
    body = MissionCreate(drone_id=f"REC-{marker}", inter_id=f"I-{marker}", source_profile_id="direct")
    initial = {"video_src": str(CLIP), "telemetry_source": "srt", "telemetry_file_path": str(SRT)}
    changed = {**initial, "video_src": str(duplicate)}
    first = await orchestrator.create_manual_mission(body, direct=initial)
    assert first["status"] == "running"
    assert first["context_snapshot"]["recording"]["capture_origin_utc"] == "2026-04-03T06:29:02.528000+00:00"

    other = body.model_copy(update={"drone_id": f"REC-OTHER-{marker}"})
    active = await orchestrator.create_manual_mission(other, direct=changed)
    assert active["id"] == first["id"]
    await orchestrator.stop_mission(first["id"], "test stop")

    store = ReplayV2MetricStoreAdapter(async_session_maker)
    source = first["context_snapshot"]["source_profile_id"]
    topic = build_replay_v2_topics(source).statistics

    def stats(message_id):
        return MessageEnvelope({
            "message_id": message_id,
            "msg_type": "uav_stats",
            "schema_version": "uav_stats/v1",
            "source_system": "uav_traffic_analyzer_ai",
            "occurred_at": "2026-04-03T06:29:02.528Z",
            "produced_at": "2026-12-02T02:30:00Z",
            "intersection_id": body.inter_id,
            "data": {"mission_id": first["id"], "source_profile_id": source, "cars": 1},
        }, topic, 0, 10)

    async def count_old_samples():
        async with async_session_maker() as session:
            return await session.scalar(select(func.count()).select_from(ReplayV2TrafficMetricSample).where(
                ReplayV2TrafficMetricSample.mission_id == first["id"]
            ))

    await store.persist(stats(f"before-{marker}"))
    with pytest.raises(MissionError) as check:
        await orchestrator.create_manual_mission(other, direct=changed)
    assert check.value.code == "recording_confirmation_required"
    assert await count_old_samples() == 1
    checked = other.model_copy(update={"confirmation_token": check.value.context["confirmation_token"]})
    with pytest.raises(MissionError, match="telemetry"):
        await orchestrator.create_manual_mission(checked, direct={**changed, "telemetry_file_path": str(bad_srt)})
    assert await count_old_samples() == 1
    replacements = await asyncio.gather(*[
        orchestrator.create_manual_mission(checked, direct=changed) for _ in range(2)
    ])
    assert replacements[0]["id"] == replacements[1]["id"]
    assert len(pipeline.started) == 2
    assert await count_old_samples() == 0
    assert (await store.persist(stats(f"late-{marker}"))).dispatch_status == "dispatched"
    assert await count_old_samples() == 0

    current = replacements[0]
    await orchestrator.stop_mission(current["id"], "test stop")
    with pytest.raises(MissionError) as check_failed_launch:
        await orchestrator.create_manual_mission(other, direct=changed)
    checked_again = other.model_copy(update={
        "confirmation_token": check_failed_launch.value.context["confirmation_token"],
    })

    async def fail_after_commit(**kwargs):
        raise RuntimeError("test detector failure")

    pipeline.start = fail_after_commit
    failed = await orchestrator.create_manual_mission(checked_again, direct=changed)
    assert failed["status"] == "failed"
    assert (await orchestrator.get_mission(current["id"]))["superseded_at"] is not None
    assert await count_old_samples() == 0


@pytest.mark.asyncio
async def test_reviewed_history_retires_duplicates_and_keeps_human_review():
    marker = uuid4().hex[:10]
    sha = marker.ljust(64, "a")
    drone_id = f"DR-{marker}"
    source = f"SRC-{marker}"
    old_id = f"MSN-old-{marker}"
    keep_id = f"MSN-keep-{marker}"
    when = datetime(2026, 4, 3, 6, 29, tzinfo=UTC)
    window = when.replace(minute=25)
    async with async_session_maker() as session:
        async with session.begin():
            session.add(DroneRecord(id=drone_id, name=drone_id))
            await session.flush()
            for mission_id, created in ((old_id, when), (keep_id, when + timedelta(minutes=1))):
                session.add(MissionRecord(
                    id=mission_id, drone_id=drone_id, name=mission_id, trigger_type="manual",
                    inter_id="I-history", road_data_version="unverified", status="completed",
                    scheduled_start_at=created, scheduled_end_at=created + timedelta(hours=1),
                    created_at=created,
                    context_snapshot={"input_files": {"video": {"sha256": sha}}},
                ))
                session.add(ReplayV2Mission(
                    id=mission_id, inter_id="I-history", source_profile_id=source,
                    status="sealed", started_at=when, created_at=created, updated_at=created,
                ))
            for mission_id, count in ((old_id, 30), (keep_id, 10)):
                session.add(ReplayV2IntersectionMetric5Min(
                    id=f"stat-{mission_id}", mission_id=mission_id, inter_id="I-history",
                    source_profile_id=source, calc_version="replay-v2-aggregate/v1",
                    window_start=window, window_end=window + timedelta(minutes=5),
                    vehicle_count=count,
                ))
            session.add(AiEvent(
                id=f"event-{marker}", source_event_id=f"external-{marker}", idempotency_key=marker,
                event_type="enforcement_clue", review_revision=2, reviewed_at=when,
                review_status="confirmed", payload={"mission_id": old_id},
            ))
        async with session.begin():
            manifest = await build_manifest(session, {})
            group = next(group for group in manifest["groups"] if group["video_sha256"] == sha)
            assert group["retain_mission_id"] == keep_id
            assert group["runs"][1]["human_reviews"] == 1
            await apply_manifest(session, manifest)
        async with session.begin():
            assert (await session.get(MissionRecord, keep_id)).recording_sha256 == sha
            assert (await session.get(ReplayV2Mission, old_id)).status == "superseded"
            review = await session.get(AiEvent, f"event-{marker}")
            assert review.review_status == "confirmed" and review.superseded_at is not None
            typical = await session.scalar(select(ReplayV2InterEvaluation5MinMM).where(
                ReplayV2InterEvaluation5MinMM.source_profile_id == source
            ))
            assert typical.vehicle_count == 10
            with pytest.raises(ValueError, match="history changed"):
                await apply_manifest(session, manifest)
