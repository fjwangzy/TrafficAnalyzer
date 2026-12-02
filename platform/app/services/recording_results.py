"""Transactional replacement of a recording's generated detection facts."""

from datetime import UTC, datetime

from sqlalchemy import delete, or_, select, text, update

from app.models.enforcement import EnforcementClue
from app.models.metrics import ConflictEvent, ConflictReview, TelemetryMetric, TrackEvent, TrackPoint, TrafficMetric
from app.models.mission import MissionRecord, PipelineRecord
from app.models.replay_v2 import (
    ReplayV2ConflictEvent, ReplayV2DirtyWindow, ReplayV2Episode,
    ReplayV2IntersectionMetric5Min, ReplayV2LaneMetric5Min, ReplayV2LinkMetric5Min,
    ReplayV2Maneuver, ReplayV2Mission, ReplayV2TelemetryMetric, ReplayV2TrackChunk,
    ReplayV2TrackEvent, ReplayV2TrackGroup, ReplayV2TrackPoint, ReplayV2TrackRelation,
    ReplayV2TrackWindow, ReplayV2TrafficMetricSample, ReplayV2TurnMetric5Min,
)
from app.models.survey import AiEvent, EvidencePackage, EventOutbox

CANONICAL_FACTS = (TrackPoint, TrackEvent, TelemetryMetric, TrafficMetric)
REPLAY_FACTS = (
    ReplayV2DirtyWindow, ReplayV2TrackWindow, ReplayV2TrackGroup,
    ReplayV2TrackRelation, ReplayV2Episode, ReplayV2Maneuver, ReplayV2TrackPoint,
    ReplayV2TrackEvent, ReplayV2TelemetryMetric, ReplayV2TrafficMetricSample,
    ReplayV2IntersectionMetric5Min, ReplayV2LaneMetric5Min,
    ReplayV2LinkMetric5Min, ReplayV2TurnMetric5Min,
)


async def recording_write_lock(session, *, exclusive=False):
    # Ingestion and aggregates take shared locks. Rare replacements take the
    # exclusive lock because typical statistics span multiple recordings.
    if session.get_bind().dialect.name == "postgresql":
        if exclusive:
            await session.execute(text("SELECT pg_advisory_xact_lock(174632816, 1)"))
        else:
            await session.execute(text("SELECT pg_advisory_xact_lock_shared(174632816, 1)"))


async def lock_recording(session, sha256: str):
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:identity, 0))"),
            {"identity": "uav-recording:" + sha256},
        )


def recorded_identity(sha256):
    return or_(
        MissionRecord.recording_sha256 == sha256,
        MissionRecord.context_snapshot["input_files"]["video"]["sha256"].as_string() == sha256,
        MissionRecord.context_snapshot["recording_identity_evidence"]["sha256"].as_string() == sha256,
    )


async def is_superseded(session, data: dict) -> bool:
    mission_id = data.get("mission_id")
    pipeline_id = data.get("pipeline_id")
    if (not mission_id and not pipeline_id) or session.get_bind().dialect.name != "postgresql":
        return False
    if mission_id:
        condition = MissionRecord.id == mission_id
    else:
        condition = MissionRecord.id == select(PipelineRecord.mission_id).where(
            PipelineRecord.id == pipeline_id
        ).scalar_subquery()
    return bool(await session.scalar(
        select(MissionRecord.id).where(condition, MissionRecord.superseded_at.is_not(None))
    ))


async def retire_result(session, mission: MissionRecord) -> None:
    """Called with the exclusive result lock in the ownership transaction."""
    from app.services.incremental_replay_jobs import IncrementalReplayJobs, aware
    from app.services.replay_v2_metric_store import ReplayV2MetricStoreAdapter

    mission_id = mission.id
    retired_at = datetime.now(UTC)
    mission.superseded_at = retired_at
    for model in CANONICAL_FACTS + REPLAY_FACTS:
        if model is ReplayV2IntersectionMetric5Min:
            continue
        await session.execute(delete(model).where(model.mission_id == mission_id))

    await session.execute(delete(ReplayV2TrackChunk).where(
        ReplayV2TrackChunk.payload["mission_id"].as_string() == mission_id
    ))
    canonical_conflict = ConflictEvent.mission_id == mission_id
    keep_conflict = (
        ConflictEvent.id.in_(select(ConflictReview.event_id))
        | ConflictEvent.source_message_id.in_(select(EvidencePackage.source_event_id))
        | ConflictEvent.id.in_(select(EvidencePackage.source_event_id))
    )
    await session.execute(update(ConflictEvent).where(canonical_conflict, keep_conflict).values(
        superseded_at=retired_at
    ))
    await session.execute(delete(ConflictEvent).where(
        canonical_conflict, ConflictEvent.superseded_at.is_(None)
    ))

    ai_lineage = AiEvent.payload["mission_id"].as_string() == mission_id
    await session.execute(update(AiEvent).where(ai_lineage).values(superseded_at=retired_at))
    await session.execute(delete(AiEvent).where(
        ai_lineage,
        AiEvent.reviewed_at.is_(None),
        AiEvent.review_revision <= 1,
        AiEvent.task_id.is_(None),
        ~AiEvent.id.in_(select(EventOutbox.event_id)),
        ~AiEvent.id.in_(select(EnforcementClue.event_id).where(EnforcementClue.evidence_package_id.is_not(None))),
        ~AiEvent.id.in_(select(EvidencePackage.owner_id).where(EvidencePackage.owner_id.is_not(None))),
        ~AiEvent.id.in_(select(EvidencePackage.source_event_id).where(EvidencePackage.source_event_id.is_not(None))),
    ))

    await session.execute(delete(ReplayV2ConflictEvent).where(
        ReplayV2ConflictEvent.mission_id == mission_id,
        ~ReplayV2ConflictEvent.id.in_(select(EvidencePackage.owner_id).where(
            EvidencePackage.owner_type == "replay_v2_conflict", EvidencePackage.owner_id.is_not(None)
        )),
        ~ReplayV2ConflictEvent.id.in_(select(EvidencePackage.source_event_id).where(
            EvidencePackage.source_event_id.is_not(None)
        )),
    ))
    replay = await session.get(ReplayV2Mission, mission_id)
    windows = list((await session.execute(
        delete(ReplayV2IntersectionMetric5Min).where(
            ReplayV2IntersectionMetric5Min.mission_id == mission_id
        ).returning(ReplayV2IntersectionMetric5Min.window_start, ReplayV2IntersectionMetric5Min.calc_version)
    )).all())
    if replay is None:
        return
    replay.status = "superseded"
    await session.flush()
    versions = replay.algorithm_versions or {}
    profile_version = versions.get("typical", "replay-v2-typical/v1")
    if versions.get("archive") == "incremental/v1":
        for window, _ in windows:
            await IncrementalReplayJobs.typical_slot(session, replay, aware(window))
    else:
        for calc_version in sorted({version for _, version in windows}):
            await ReplayV2MetricStoreAdapter(None)._rebuild_typical_matrix(
                session, source_profile_id=replay.source_profile_id,
                calc_version=calc_version, profile_version=profile_version,
            )
