"""Review and apply historical duplicate cleanup without inferring old bytes from paths."""

import re
from collections import defaultdict

from sqlalchemy import func, select

from app.models.metrics import ConflictEvent, ConflictReview
from app.models.mission import MissionRecord, VideoSourceRecord
from app.models.replay_v2 import ReplayV2ConflictEvent, ReplayV2Mission, ReplayV2TrackEvent
from app.models.survey import AiEvent, EvidencePackage
from app.services.recording_results import (
    CANONICAL_FACTS, REPLAY_FACTS, lock_recording, recording_write_lock, retire_result,
)

ACTIVE_STATUSES = {"pending", "starting", "running"}


def identity_evidence(mission, attestations):
    snapshot = mission.context_snapshot or {}
    video = (snapshot.get("input_files") or {}).get("video") or {}
    if mission.recording_sha256:
        return {"sha256": mission.recording_sha256, "source": "recording_reservation"}
    if re.fullmatch(r"[0-9a-f]{64}", str(video.get("sha256") or "")):
        return {"sha256": video["sha256"], "source": "historical_input_manifest"}
    return (snapshot.get("recording_identity_evidence") or attestations.get(mission.id))


async def build_manifest(session, attestations):
    pairs = (await session.execute(
        select(MissionRecord, VideoSourceRecord.location)
        .outerjoin(VideoSourceRecord, VideoSourceRecord.id == MissionRecord.video_source_id)
        .where(MissionRecord.superseded_at.is_(None))
        .order_by(MissionRecord.created_at.desc(), MissionRecord.id.desc())
    )).all()
    groups = defaultdict(list)
    pending = []
    for mission, path in pairs:
        evidence = identity_evidence(mission, attestations)
        if not evidence:
            if path and mission.video_source_id and "://" not in path and mission.status != "skipped":
                pending.append({
                    "mission_id": mission.id, "current_video_path": path,
                    "reason": "historical_video_identity_unverified",
                })
            continue
        groups[evidence["sha256"]].append((mission, evidence))

    plans = []
    for sha256, rows in sorted(groups.items()):
        if len(rows) == 1 and rows[0][0].recording_sha256 == sha256:
            continue
        runs = []
        winner = None
        active = any(mission.status in ACTIVE_STATUSES for mission, _ in rows)
        for mission, evidence in rows:
            replay = await session.get(ReplayV2Mission, mission.id)
            counts = {}
            for model in (*CANONICAL_FACTS, *REPLAY_FACTS, ConflictEvent, ReplayV2ConflictEvent):
                counts[model.__tablename__] = await session.scalar(
                    select(func.count()).select_from(model).where(model.mission_id == mission.id)
                )
            ai_ids = select(AiEvent.id).where(AiEvent.payload["mission_id"].as_string() == mission.id)
            reviews = await session.scalar(select(func.count()).select_from(ConflictReview).where(
                ConflictReview.event_id.in_(select(ConflictEvent.id).where(ConflictEvent.mission_id == mission.id))
            ))
            evidence_ids = (
                select(ReplayV2ConflictEvent.id).where(ReplayV2ConflictEvent.mission_id == mission.id)
            )
            evidence_count = await session.scalar(select(func.count()).select_from(EvidencePackage).where(
                EvidencePackage.owner_id.in_(evidence_ids)
                | EvidencePackage.owner_id.in_(ai_ids)
                | EvidencePackage.source_event_id.in_(
                    select(ConflictEvent.source_message_id).where(ConflictEvent.mission_id == mission.id)
                )
            ))
            ai_count = await session.scalar(select(func.count()).select_from(AiEvent).where(
                AiEvent.id.in_(ai_ids), AiEvent.reviewed_at.is_not(None)
            ))
            complete = bool(
                replay and replay.status == "sealed"
                and counts[ReplayV2TrackEvent.__tablename__] == replay.journey_count
            )
            if complete and winner is None:
                winner = mission.id
            runs.append({
                "mission_id": mission.id, "status": mission.status,
                "replay_status": replay.status if replay else None, "complete": complete,
                "identity_evidence": evidence, "fact_counts": counts,
                "linked_evidence_packages": evidence_count, "human_reviews": reviews + ai_count,
            })
        plans.append({
            "video_sha256": sha256, "runs": runs,
            "retain_mission_id": winner if not active else None,
            "pending_reason": "active_mission" if active else "no_verified_complete_run" if winner is None else None,
        })
    return {"version": 1, "groups": plans, "pending_identity": pending, "attestations": attestations}


async def apply_manifest(session, expected):
    # Follow the same lock order as interactive replacement.
    for group in expected["groups"]:
        await lock_recording(session, group["video_sha256"])
    await recording_write_lock(session, exclusive=True)
    current = await build_manifest(session, expected["attestations"])
    if current != expected:
        raise ValueError("history changed since review; generate a fresh manifest")
    for group in current["groups"]:
        winner_id = group["retain_mission_id"]
        sha256 = group["video_sha256"]
        for run in group["runs"]:
            mission = await session.get(MissionRecord, run["mission_id"])
            mission.context_snapshot = {
                **mission.context_snapshot, "recording_identity_evidence": run["identity_evidence"],
            }
            if winner_id and mission.id != winner_id:
                await retire_result(session, mission)
        if winner_id:
            await session.flush()
            winner = await session.get(MissionRecord, winner_id)
            winner.recording_sha256 = sha256
