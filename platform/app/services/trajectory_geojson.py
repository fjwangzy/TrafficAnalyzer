"""On-demand, read-only PG export. Online workers retain no export features."""

import json
import math
import tempfile
from datetime import timedelta

from sqlalchemy import literal, select, text

from app.models.metrics import TrackEvent, TrackPoint
from app.models.replay_v2 import ReplayV2Mission, ReplayV2TrackEvent, ReplayV2TrackPoint, replay_time_quality


class GeoJSONWriter:
    """Stream one MultiLineString per track with at most one pending point."""

    def __init__(self, output, metadata):
        self.output = output
        self.output.write(
            (json.dumps({"type": "FeatureCollection", **metadata})[:-1] + ',"features":[').encode()
        )
        self.track = None
        self.props = None
        self.pending = None
        self.last_seq = None
        self.last_time = None
        self.open_feature = self.open_segment = False
        self.features = self.segment_count = self.point_count = self.valid_count = 0

    def write(self, value):
        self.output.write(value.encode())

    def break_segment(self):
        if self.open_segment:
            self.write("]")
        self.open_segment = False
        self.pending = None

    def finish_track(self):
        if self.track is None:
            return
        self.break_segment()
        props = {
            **self.props,
            "stored_point_count": self.point_count,
            "valid_gcj02_point_count": self.valid_count,
        }
        if self.open_feature:
            self.write(
                ']},"properties":' + json.dumps(props, ensure_ascii=False, allow_nan=False) + "}"
            )
        else:
            if self.features:
                self.write(",")
            self.write(
                json.dumps(
                    {
                        "type": "Feature",
                        "id": self.track,
                        "geometry": None,
                        "properties": {**props, "spatial_status": "no_contiguous_gcj02_segment"},
                    },
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )
        self.features += 1

    def add(self, row):
        identity = row["identity"]
        if identity != self.track:
            self.finish_track()
            self.track = identity
            self.props = {
                k: row[k]
                for k in (
                    "mission_id",
                    "track_id",
                    "vehicle_class",
                    "turn_behavior",
                    "source_profile_id",
                    "source_point_count",
                    "retained_point_count",
                )
            }
            if "started_at" in row:
                self.props.update(started_at=row["started_at"], ended_at=row["ended_at"])
            if "time_quality" in row:
                self.props["time_quality"] = row["time_quality"]
            self.pending = self.last_seq = self.last_time = None
            self.open_feature = self.open_segment = False
            self.segment_count = self.point_count = self.valid_count = 0
        seq = row["point_seq"]
        if seq is None:
            return
        self.point_count += 1
        boundaries = row.get("boundary") or []
        timestamp = row.get("point_time")
        gap = (self.last_seq is not None and seq != self.last_seq + 1) or any(
            "gap" in str(v) for v in boundaries
        )
        if timestamp is not None and self.last_time is not None:
            gap |= timestamp - self.last_time > 2.5 or timestamp < self.last_time
        self.last_seq, self.last_time = seq, timestamp
        coordinate = row["coordinate"]
        valid = (
            isinstance(coordinate, (tuple, list))
            and len(coordinate) == 2
            and all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                for v in coordinate
            )
            and -180 <= coordinate[0] <= 180
            and -90 <= coordinate[1] <= 90
        )
        if gap or not valid:
            self.break_segment()
        if not valid:
            return
        self.valid_count += 1
        encoded = json.dumps(coordinate, allow_nan=False)
        if self.open_segment:
            self.write("," + encoded)
        elif self.pending is None:
            self.pending = encoded
        else:
            if not self.open_feature:
                if self.features:
                    self.write(",")
                self.write(
                    '{"type":"Feature","id":'
                    + json.dumps(identity)
                    + ',"geometry":{"type":"MultiLineString","coordinates":['
                )
                self.open_feature = True
            if self.segment_count:
                self.write(",")
            self.write("[" + self.pending + "," + encoded)
            self.pending = None
            self.open_segment = True
            self.segment_count += 1

    def finish(self):
        self.finish_track()
        self.write('],"exported_track_count":' + str(self.features) + "}")
        self.output.seek(0)


class PostgresTrajectoryGeoJSON:
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def export(self, intersection_id, mission_id, dataset="replay_v2"):
        if dataset not in {"replay_v2", "canonical"}:
            raise ValueError("unsupported trajectory dataset")
        output = tempfile.TemporaryFile(mode="w+b")
        try:
            async with self.session_maker() as session:
                await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                await session.execute(text("SET TRANSACTION READ ONLY"))
                time_basis = None
                time_quality = "ingest_only"
                if dataset == "replay_v2":
                    mission = (
                        await session.execute(
                            select(ReplayV2Mission).where(
                                ReplayV2Mission.id == mission_id,
                                ReplayV2Mission.inter_id == intersection_id,
                                ReplayV2Mission.status != "superseded",
                            )
                        )
                    ).scalar_one_or_none()
                    if mission is None:
                        raise LookupError("Mission not found for this intersection")
                    status = mission.status
                    time_basis = mission.started_at
                    time_quality = replay_time_quality(mission.algorithm_versions)
                    event, point = ReplayV2TrackEvent, ReplayV2TrackPoint
                    if status != "sealed" and not await session.scalar(
                        select(event.id)
                        .where(event.mission_id == mission_id, event.inter_id == intersection_id)
                        .limit(1)
                    ):
                        raise LookupError("Mission has no committed trajectories")
                    statement = select(
                        event.id.label("identity"),
                        event.mission_id,
                        event.track_id,
                        event.vehicle_class,
                        event.turn_behavior,
                        event.source_profile_id,
                        event.source_point_count,
                        event.retained_point_count,
                        event.started_offset_ms.label("started_at"),
                        event.ended_offset_ms.label("ended_at"),
                        point.point_seq,
                        point.offset_ms.label("point_time"),
                        point.longitude_gcj02.label("lon"),
                        point.latitude_gcj02.label("lat"),
                        point.sampling_boundary.label("boundary"),
                    ).outerjoin(
                        point,
                        (point.mission_id == event.mission_id) & (point.track_id == event.track_id),
                    )
                else:
                    event, point = TrackEvent, TrackPoint
                    exists = await session.scalar(
                        select(event.id)
                        .where(event.mission_id == mission_id, event.inter_id == intersection_id)
                        .limit(1)
                    )
                    if exists is None:
                        raise LookupError(
                            "No committed trajectories for this Mission and intersection"
                        )
                    status = "committed_tracks_only"
                    statement = select(
                        event.id.label("identity"),
                        event.mission_id,
                        event.track_id,
                        event.vehicle_class,
                        event.turn_behavior,
                        event.source_profile_id,
                        literal(None).label("source_point_count"),
                        literal(None).label("retained_point_count"),
                        event.started_at,
                        event.ended_at,
                        event.time_quality,
                        point.point_seq,
                        point.observed_at.label("point_time"),
                        point.position_gcj02.label("position"),
                    ).outerjoin(
                        point,
                        (point.track_event_id == event.id) & (point.inter_id == event.inter_id),
                    )
                statement = (
                    statement.where(
                        event.mission_id == mission_id, event.inter_id == intersection_id
                    )
                    .order_by(event.id, point.point_seq)
                    .execution_options(yield_per=1000)
                )
                writer = GeoJSONWriter(
                    output,
                    {
                        "coordinate_system": "GCJ02",
                        "source": "postgresql",
                        "dataset": dataset,
                        "mission_id": mission_id,
                        "intersection_id": intersection_id,
                        "mission_status": status,
                        "completeness": "complete" if status == "sealed" else "committed_partial",
                        "geometry_source": "persisted_points",
                        **({"mission_started_at": time_basis.isoformat() if time_basis else None,
                            "time_quality": time_quality} if dataset == "replay_v2" else {}),
                    },
                )
                result = await session.stream(statement)
                try:
                    async for mapping in result.mappings():
                        row = dict(mapping)
                        for key in ("started_at", "ended_at"):
                            value = row[key]
                            if dataset == "replay_v2":
                                value = time_basis + timedelta(milliseconds=value) if time_basis and value is not None else None
                            row[key] = value.isoformat() if value is not None else None
                        if dataset == "replay_v2":
                            row["coordinate"] = [row.pop("lon"), row.pop("lat")]
                            if row["point_time"] is not None:
                                row["point_time"] /= 1000
                        else:
                            position = row.pop("position") or {}
                            row["coordinate"] = [
                                position.get("longitude"),
                                position.get("latitude"),
                            ]
                            if row["point_time"] is not None:
                                row["point_time"] = row["point_time"].timestamp()
                        writer.add(row)
                finally:
                    await result.close()
                writer.finish()
            return output
        except BaseException:
            output.close()
            raise
