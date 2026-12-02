"""Persist event keyframes locally first and archive verified JPEGs to RustFS."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import re
from functools import lru_cache

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from botocore.session import get_session
from sqlalchemy import select, update

from app.core.config import settings
from app.models.survey import EvidenceItem, EvidencePackage
from app.services.survey_storage import ContentAddressedStore

logger = logging.getLogger(__name__)

PENDING = "rustfs_pending"
ARCHIVED = "rustfs"
_RETRY_SECONDS = 5
_BATCH_SIZE = 32


def new_event_keyframe_backend() -> str:
    return PENDING if settings.rustfs_enabled else "managed"


def archive_status(backend: str) -> str:
    if backend == ARCHIVED:
        return "archived"
    if backend == PENDING:
        return "pending"
    return "local"


def archive_reference_fields(item: EvidenceItem) -> dict[str, str]:
    if item.storage_backend not in {PENDING, ARCHIVED}:
        return {}
    return {
        "archive_status": archive_status(item.storage_backend),
        "integrity_status": "hash_verified",
        "storage_backend": "rustfs" if item.storage_backend == ARCHIVED else "managed",
    }


def register_event_snapshot(session, value: dict, storage_root: str) -> list[str]:
    data = value["data"]
    encoded = data.pop("event_snapshot_jpeg", None)
    width = data.pop("event_snapshot_width", None)
    height = data.pop("event_snapshot_height", None)
    if not encoded:
        return []
    try:
        snapshot = base64.b64decode(encoded, validate=True)
        if not snapshot.startswith(b"\xff\xd8") or not snapshot.endswith(b"\xff\xd9"):
            raise ValueError("event snapshot is not a JPEG")
        stored = ContentAddressedStore(storage_root).ingest_bytes(snapshot)
        if ContentAddressedStore._hash_file(stored.path) != (stored.sha256, stored.size_bytes):
            raise OSError("stored snapshot failed verification")
    except (TypeError, ValueError):
        data["evidence_status"] = "snapshot_decode_failed"
        return []
    except OSError:
        logger.warning("Event snapshot local write or verification failed")
        data["evidence_status"] = "snapshot_storage_failed"
        return []
    message_id = value["message_id"]
    evidence_id = hashlib.sha256(f"stats-evidence:{message_id}".encode()).hexdigest()[:40]
    package_id = hashlib.sha256(f"stats-package:{message_id}".encode()).hexdigest()[:40]
    package = EvidencePackage(
        id=package_id,
        task_id=None,
        owner_type="ai_event_candidate",
        owner_id=message_id,
        source_event_id=message_id,
        integrity_status="hash_verified",
        manifest_hash=stored.sha256,
    )
    session.add(package)
    session.add(EvidenceItem(
        id=evidence_id,
        package=package,
        package_id=package_id,
        kind="event_keyframe",
        storage_backend=new_event_keyframe_backend(),
        storage_key=stored.storage_key,
        sha256=stored.sha256,
        media_type="image/jpeg",
        size_bytes=stored.size_bytes,
        item_metadata={
            "width": width,
            "height": height,
            "frame_timestamp_sec": (value.get("source_time_raw") or {}).get("frame_timestamp_sec"),
        },
    ))
    data["evidence_refs"] = [{
        "id": evidence_id,
        "kind": "event_keyframe",
        "url": f"/api/v1/survey-evidence/{evidence_id}/content",
        "sha256": stored.sha256,
    }]
    return [f"uav_evidence_items:{evidence_id}"]


class RustFSUnavailable(RuntimeError):
    pass


class RustFSIntegrityError(RuntimeError):
    pass


def _object_key(item: EvidenceItem) -> str:
    sha256 = item.sha256
    expected = f"objects/{sha256[:2]}/{sha256}"
    if not re.fullmatch(r"[0-9a-f]{64}", sha256) or item.storage_key != expected or item.size_bytes <= 0:
        raise RustFSIntegrityError("event keyframe has an invalid content address")
    return f"event-keyframes/v1/{expected}"


def _check_bytes(item: EvidenceItem, content: bytes) -> bytes:
    if len(content) != item.size_bytes or hashlib.sha256(content).hexdigest() != item.sha256:
        raise RustFSIntegrityError("event keyframe failed size or SHA-256 verification")
    return content


@lru_cache(maxsize=1)
def _s3_client(endpoint: str, access_key: str, secret_key: str):
    return get_session().create_client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=2,
            read_timeout=5,
            retries={"total_max_attempts": 1},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def rustfs_client():
    if not settings.rustfs_enabled:
        raise RustFSUnavailable("RustFS is disabled")
    return _s3_client(
        settings.rustfs_endpoint,
        settings.rustfs_access_key.get_secret_value(),
        settings.rustfs_secret_key.get_secret_value(),
    )


def read_archived_keyframe(item: EvidenceItem) -> bytes:
    key = _object_key(item)
    try:
        result = rustfs_client().get_object(Bucket=settings.rustfs_bucket, Key=key)
        body = result["Body"]
        try:
            if result["ContentLength"] != item.size_bytes:
                raise RustFSIntegrityError("RustFS event keyframe has an unexpected size")
            return _check_bytes(item, body.read(item.size_bytes + 1))
        finally:
            body.close()
    except ClientError as exc:
        if exc.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
            raise RustFSIntegrityError("RustFS event keyframe is missing") from None
        raise RustFSUnavailable("RustFS event keyframe is unavailable") from None
    except (BotoCoreError, OSError):
        raise RustFSUnavailable("RustFS event keyframe is unavailable") from None


def _archive(item: EvidenceItem, storage: ContentAddressedStore) -> None:
    key = _object_key(item)
    with storage.resolve(item.storage_key).open("rb") as handle:
        content = _check_bytes(item, handle.read(item.size_bytes + 1))
    try:
        rustfs_client().put_object(
            Bucket=settings.rustfs_bucket, Key=key, Body=content, ContentType="image/jpeg",
        )
    except (BotoCoreError, ClientError, OSError):
        raise RustFSUnavailable("RustFS event keyframe upload failed") from None
    read_archived_keyframe(item)


class EventKeyframeArchiveWorker:
    """Resume pending evidence items after restart, independently of Kafka."""

    def __init__(self, session_maker):
        self._session_maker = session_maker
        self._storage = ContentAddressedStore(settings.survey_storage_dir)
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="event-keyframe-archive")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            await self._task

    async def _run(self) -> None:
        cursor = ""
        while not self._stop.is_set():
            try:
                async with self._session_maker() as session:
                    items = (await session.scalars(
                        select(EvidenceItem).where(
                            EvidenceItem.storage_backend == PENDING,
                            EvidenceItem.id > cursor,
                        ).order_by(EvidenceItem.id).limit(_BATCH_SIZE)
                    )).all()
                for item in items:
                    if self._stop.is_set():
                        return
                    cursor = item.id
                    try:
                        await asyncio.to_thread(_archive, item, self._storage)
                    except RustFSUnavailable:
                        logger.warning("RustFS unavailable; event keyframes remain pending")
                        break
                    except (OSError, ValueError, RustFSIntegrityError) as exc:
                        logger.warning("Keyframe archive still pending for evidence %s (%s)", item.id, type(exc).__name__)
                        continue
                    async with self._session_maker() as session, session.begin():
                        await session.execute(update(EvidenceItem).where(
                            EvidenceItem.id == item.id,
                            EvidenceItem.storage_backend == PENDING,
                        ).values(storage_backend=ARCHIVED))
                else:
                    if len(items) == _BATCH_SIZE:
                        continue
                    cursor = ""
            except Exception as exc:
                logger.error("Keyframe archive poll failed (%s)", type(exc).__name__)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=_RETRY_SECONDS)
            except TimeoutError:
                pass
