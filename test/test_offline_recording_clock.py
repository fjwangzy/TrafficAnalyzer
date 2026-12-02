import json
from datetime import datetime, timedelta
from types import SimpleNamespace

from nodes.KafkaProducerNode import KafkaProducerNode
from utils_local.trajectory_sampling import compact_journey


def test_offline_event_and_track_use_their_source_frames_across_window_boundary(monkeypatch):
    origin = datetime.fromisoformat("2026-04-03T06:29:59.900+00:00")
    monkeypatch.setenv("RECORDING_CLOCK_JSON", json.dumps({
        "capture_origin_utc": origin.isoformat(), "time_source": "srt",
    }))
    publisher = KafkaProducerNode.__new__(KafkaProducerNode)
    publisher.camera_id = 10
    publisher.intersection_id = "I-XQH"
    publisher.storage_profile = "replay_v2"
    publisher._replay_source_start_sec = 0.0
    trigger = SimpleNamespace(timestamp=0.150, telemetry=None)
    event = publisher._canonical_envelope("uav_conflict", {}, trigger)
    assert datetime.fromisoformat(event["occurred_at"]) == origin + timedelta(milliseconds=150)
    assert event["time_quality"] == "reconstructed"
    assert event["data"]["offset_ms"] == 150
    assert event["data"]["mission_capture_started_at"] == origin.isoformat()

    points = [
        {
            "source_timestamp_sec": value / 1000, "offset_ms": value,
            "pixel": [float(value), 0.0], "enu_m": [value / 1000, 0.0],
            "speed": {"ema_kmh": 10.0},
        }
        for value in (0, 100, 170)
    ]
    journey = {"points": points, "source_point_count": len(points)}
    compact_journey(journey, time_basis=origin.isoformat(), policy={"enabled": False})
    windows = journey["sampling"]["full_sequence_summary"]["windows"]
    assert [datetime.fromisoformat(window["window_start"]).minute for window in windows] == [25, 30]

    flush = SimpleNamespace(timestamp=5.0, telemetry={"recorded_at": "2026-12-02T01:02:03Z"})
    track = publisher._canonical_envelope("uav_track_complete", journey, flush)
    assert datetime.fromisoformat(track["occurred_at"]) == origin + timedelta(milliseconds=170)
    assert track["data"]["started_at"] == origin.isoformat()
    assert track["data"]["offset_ms"] == 170
    assert track["produced_at"] != track["occurred_at"]


def test_offline_enforcement_clue_identity_is_scoped_to_mission(monkeypatch):
    monkeypatch.setenv("RECORDING_CLOCK_JSON", json.dumps({
        "capture_origin_utc": "2026-04-03T06:29:00+00:00", "time_source": "srt",
    }))
    publisher = KafkaProducerNode.__new__(KafkaProducerNode)
    publisher.camera_id = 10
    publisher.intersection_id = "I-XQH"
    publisher.mission_id = "MSN-ONE"
    frame = SimpleNamespace(timestamp=2.5)
    payload = {"source_event_id": "enforcement:dwell:rule:track:2500"}
    first = publisher._canonical_envelope("uav_enforcement_clue", payload, frame)
    repeat = publisher._canonical_envelope("uav_enforcement_clue", payload, frame)
    publisher.mission_id = "MSN-TWO"
    second = publisher._canonical_envelope("uav_enforcement_clue", payload, frame)
    assert first["data"]["source_event_id"] == repeat["data"]["source_event_id"]
    assert first["data"]["source_event_id"] != second["data"]["source_event_id"]
    assert first["occurred_at"] == second["occurred_at"] == "2026-04-03T06:29:02.500000+00:00"
