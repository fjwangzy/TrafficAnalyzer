import io
from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v1.trajectories import export_trajectory_geojson
from app.services.trajectory_geojson import GeoJSONWriter, PostgresTrajectoryGeoJSON


def row(seq, coordinate=(117.0, 36.0), identity="one", boundary=()):
    return dict(
        identity=identity,
        mission_id="M",
        track_id=identity,
        vehicle_class="motor",
        turn_behavior="straight",
        source_profile_id="S",
        source_point_count=20,
        retained_point_count=6,
        point_seq=seq,
        coordinate=list(coordinate) if coordinate else None,
        point_time=seq * 0.1 if seq is not None else None,
        boundary=boundary,
    )


def test_streamed_geometry_breaks_on_missing_points_and_explicit_gap():
    output = io.BytesIO()
    writer = GeoJSONWriter(output, {"coordinate_system": "GCJ02"})
    for r in [
        row(0),
        row(1),
        row(2, None),
        row(3),
        row(4),
        row(5, boundary=["source_gap"]),
        row(6),
        row(0, identity="two"),
    ]:
        writer.add(r)
    writer.finish()
    data = json.load(output)
    assert data["exported_track_count"] == 2
    assert len(data["features"][0]["geometry"]["coordinates"]) == 3
    assert all(len(segment) == 2 for segment in data["features"][0]["geometry"]["coordinates"])
    assert data["features"][1]["geometry"] is None
    assert data["features"][0]["properties"]["source_point_count"] == 20


def test_empty_export_and_long_track_are_valid():
    output = io.BytesIO()
    writer = GeoJSONWriter(output, {})
    writer.finish()
    assert json.load(output)["features"] == []
    output = io.BytesIO()
    writer = GeoJSONWriter(output, {})
    for i in range(10000):
        writer.add(row(i))
    writer.finish()
    data = json.load(output)
    assert len(data["features"][0]["geometry"]["coordinates"][0]) == 10000
    assert writer.pending is None


def test_invalid_and_nonfinite_coordinates_are_not_exported():
    output = io.BytesIO()
    writer = GeoJSONWriter(output, {})
    for i, c in enumerate([(181, 36), (117, float("nan")), (117, 36), (117.1, 36.1)]):
        writer.add(row(i, c))
    writer.finish()
    data = json.load(output)
    assert len(data["features"][0]["geometry"]["coordinates"][0]) == 2


class Rows:
    def __init__(self, rows):
        self.rows = rows
        self.closed = False

    def mappings(self):
        return self

    def __aiter__(self):
        async def iterate():
            for item in self.rows:
                yield item

        return iterate()

    async def close(self):
        self.closed = True


class Session:
    def __init__(self, rows, found=True):
        self.rows = Rows(rows)
        self.found = found
        self.statements = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def connection(self, execution_options):
        assert execution_options["isolation_level"] == "REPEATABLE READ"

    async def execute(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(
            scalar_one_or_none=lambda: SimpleNamespace(
                status="running", started_at=datetime(2026, 4, 3, 6, 29, tzinfo=UTC),
                algorithm_versions={"source_time_semantics": "reconstructed"},
            ) if self.found else None
        )

    async def stream(self, statement):
        self.statements.append(statement)
        return self.rows

    async def scalar(self, statement):
        self.statements.append(statement)
        return "one" if self.rows.rows else None


@pytest.mark.asyncio
async def test_pg_export_scopes_query_and_closes_cursor():
    rows = []
    for i in (0, 1):
        r = row(i)
        r.pop("coordinate")
        r.update(lon=117.0, lat=36.0, point_time=i * 100, started_at=0, ended_at=100)
        rows.append(r)
    session = Session(rows)
    output = await PostgresTrajectoryGeoJSON(lambda: session).export("I", "M")
    try:
        data = json.load(output)
    finally:
        output.close()
    assert data["completeness"] == "committed_partial"
    assert data["time_quality"] == "reconstructed"
    assert data["features"][0]["properties"]["ended_at"] == "2026-04-03T06:29:00.100000+00:00"
    assert session.rows.closed
    statement = session.statements[-1]
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "mission_id = 'M'" in sql and "inter_id = 'I'" in sql
    assert statement.get_execution_options()["yield_per"] == 1000


@pytest.mark.asyncio
async def test_wrong_mission_intersection_is_not_exported():
    with pytest.raises(LookupError):
        await PostgresTrajectoryGeoJSON(lambda: Session([], False)).export("wrong", "M")


@pytest.mark.asyncio
async def test_uncommitted_incomplete_mission_is_not_exported():
    with pytest.raises(LookupError, match="no committed"):
        await PostgresTrajectoryGeoJSON(lambda: Session([])).export("I", "M")


@pytest.mark.asyncio
async def test_canonical_export_uses_committed_point_table():
    rows = []
    for i in (0, 1):
        value = row(i)
        value.pop("coordinate")
        value["position"] = {"longitude": 117.0, "latitude": 36.0}
        value["point_time"] = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(seconds=i)
        value["started_at"] = datetime(2026, 12, 1, tzinfo=UTC)
        value["ended_at"] = value["started_at"] + timedelta(seconds=1)
        rows.append(value)
    session = Session(rows)
    output = await PostgresTrajectoryGeoJSON(lambda: session).export("I", "M", "canonical")
    try:
        data = json.load(output)
    finally:
        output.close()
    assert data["dataset"] == "canonical"
    assert data["features"][0]["geometry"]["coordinates"] == [[[117.0, 36.0], [117.0, 36.0]]]
    assert "uav_track_points" in str(session.statements[-1])


@pytest.mark.asyncio
async def test_failed_pg_cursor_closes_temporary_output(monkeypatch):
    output = io.BytesIO()
    monkeypatch.setattr(
        "app.services.trajectory_geojson.tempfile.TemporaryFile", lambda **kwargs: output
    )
    session = Session([row(0)])

    async def fail(_statement):
        raise RuntimeError("cursor failed")

    session.stream = fail
    with pytest.raises(RuntimeError, match="cursor failed"):
        await PostgresTrajectoryGeoJSON(lambda: session).export("I", "M")
    assert output.closed


@pytest.mark.asyncio
async def test_api_requires_auth_and_download_closes_file():
    request = SimpleNamespace(
        state=SimpleNamespace(user=None), app=SimpleNamespace(state=SimpleNamespace())
    )
    with pytest.raises(HTTPException) as exc:
        await export_trajectory_geojson("I", request, "M", "replay_v2")
    assert exc.value.status_code == 401
    output = io.BytesIO(b'{"type":"FeatureCollection","features":[]}')

    class Service:
        async def export(self, *args):
            return output

    request.state.user = {"role": "viewer"}
    request.app.state.trajectory_geojson = Service()
    response = await export_trajectory_geojson("I", request, "M\r\nunsafe", "replay_v2")
    assert "\r" not in response.headers["content-disposition"]
    chunks = [chunk async for chunk in response.body_iterator]
    assert json.loads(b"".join(chunks))["features"] == [] and output.closed
