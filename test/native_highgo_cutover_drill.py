"""Disposable PG/Timescale-to-plain-PG drill using both application Alembic heads.

Requires separate test databases with the configured schemas already initialized.
Set CUTOVER_DRILL=1 and use only disposable fixtures; this test inserts synthetic rows.
"""
import argparse
import logging
import os
from pathlib import Path
import sys

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy/native-platform"))
sys.path.insert(0, str(ROOT / "deploy/highgo-migration"))
import highgo_cutover as cutover  # noqa: E402
from cutover import resume_copy  # noqa: E402


def fixture_config(host, database, schema):
    return {"DB_HOST": host, "DB_NAME": database, "DB_SCHEMA": schema,
            "DB_PORT": os.environ["DB_PORT"], "DB_USER": os.environ["DB_USER"],
            "DB_PASSWORD": os.environ["DB_PASSWORD"], "DB_SSLMODE": "disable"}


def seed(source):
    source.execute("INSERT INTO uav_users(username,email,hashed_password,role,is_active) "
                   "VALUES ('cutover-fixture','fixture@test.invalid','synthetic-hash','admin',true)")
    source.execute("SELECT nextval('uav_users_id_seq') FROM generate_series(1, 5)")
    source.execute("""
        INSERT INTO uav_track_points (id, observed_at, track_event_id, inter_id, track_id, point_seq, pixel_x,
          source_system, source_message_id, msg_type, schema_version, produced_at, topic, partition, "offset",
          road_context_status, source_time_semantics, time_quality, quality_status, payload)
        VALUES ('point-a', '2026-11-20 14:00:00.123456+08', 'event-a', 'int-a', 'track-a', 0, 0.30000000000000004,
          'uav_traffic_analyzer_ai', 'msg-point-a', 'uav_track_complete', '2', now(), 'uav_track_complete', 0, 12,
          'none', 'timestamp', 'verified', 'verified', json_build_object('coord','GCJ-02','text','一行'||chr(10)||'二行'))
    """)
    source.execute("""
        INSERT INTO uav_conflict_events (id, occurred_at, inter_id, source_system, source_message_id, msg_type,
          schema_version, produced_at, topic, partition, "offset", road_context_status, source_time_semantics,
          time_quality, quality_status, payload)
        VALUES ('conflict-a', '2026-11-20 14:00:00.123456+08', 'int-a', 'uav_traffic_analyzer_ai', 'msg-conflict-a',
          'uav_conflict', '2', now(), 'uav_conflicts', 0, 13, 'none', 'timestamp', 'verified', 'verified', '{}')
    """)
    source.execute("""
        INSERT INTO uav_conflict_reviews
          (event_id,event_occurred_at,inter_id,review_status,revision,reviewed_by,review_reason)
        SELECT 'conflict-a', '2026-11-20 14:00:00.123456+08', 'int-a', 'confirmed', 1, id, %s
        FROM uav_users WHERE username='cutover-fixture'
    """, ("含换行\n及反斜杠\\的文本",))
    source.execute("""
        INSERT INTO uav_replay_v2_traffic_metric_samples (id, mission_id, inter_id, source_profile_id, sampled_at)
        VALUES ('sample-a', 'mission-a', 'int-a', 'profile-a', '2026-11-20 14:00:00.123456+08')
    """)
    source.execute("""
        INSERT INTO uav_replay_v2_ingest_receipts (message_id,message_hash,deployment_id,status,committed_at)
        VALUES ('msg-point-a', 'fixture-hash', 'drill', 'committed', now())
    """)
    source.execute("SELECT compress_chunk(chunk) FROM show_chunks('uav_replay_v2_traffic_metric_samples') AS chunk")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup_parent", type=Path)
    args = parser.parse_args()
    if os.environ.get("CUTOVER_DRILL") != "1":
        parser.error("CUTOVER_DRILL=1 is required for disposable test databases")
    logging.basicConfig(level=logging.INFO)
    os.umask(0o077)
    source = fixture_config("sourcepg", "uav_src", "drone")
    target = fixture_config("targetpg", "uav_highgo_test", "highgo_drone")
    heads = {table: [head] for table, head in zip(cutover.VERSION_TABLES,
                                                 ("20261019_0021", "20261104_rv2_0007"))}
    with cutover.database(source, "seed") as conn:
        seed(conn)

    def migrate(folder):
        with cutover.database(source, "test-src") as src, cutover.database(target, "test-dst") as dst:
            source_id = cutover.identity(src, source)
            target_id = cutover.identity(dst, target, target=True)
            cutover.migrate(src, source_id, source["DB_SCHEMA"], dst, target_id, target["DB_SCHEMA"], heads, folder)

    with cutover.database(target, "failure-setup") as dst:
        dst.execute("ALTER TABLE uav_track_points ADD CHECK (id <> 'point-a')")
    try:
        migrate(args.backup_parent / "failure")
    except psycopg.errors.CheckViolation:
        pass
    else:
        raise AssertionError("Target check constraint must block the import")
    with cutover.database(target, "rolled-back") as dst:
        tables, _, _ = cutover.installed(dst, target["DB_SCHEMA"], heads)
        cutover.tables_empty(dst, target["DB_SCHEMA"], tables)
        constraints = dst.execute("SELECT conname FROM pg_constraint WHERE conrelid='uav_track_points'::regclass "
                                  "AND pg_get_constraintdef(oid) LIKE '%point-a%'").fetchall()
        assert len(constraints) == 1
        dst.execute(sql.SQL("ALTER TABLE uav_track_points DROP CONSTRAINT {}").format(sql.Identifier(constraints[0][0])))

    backup = args.backup_parent / "success"
    migrate(backup)

    def verify():
        with cutover.database(source, "verify-src", readonly=True) as src, cutover.database(target, "verify-dst", readonly=True) as dst:
            return cutover.verify(src, cutover.identity(src, source), source["DB_SCHEMA"],
                                  dst, cutover.identity(dst, target, target=True), target["DB_SCHEMA"], heads, backup)

    manifest = verify()
    assert len(manifest["tables"]) >= 60
    for table in ("uav_users", "uav_track_points", "uav_conflict_events", "uav_conflict_reviews",
                  "uav_replay_v2_ingest_receipts", "uav_replay_v2_traffic_metric_samples"):
        assert manifest["tables"][table]["content"]["rows"] == 1
    assert manifest["sequences"]["uav_users_id_seq"]["next"] == 7
    with cutover.database(source, "resume-src") as src, cutover.database(target, "resume-dst") as dst:
        resume_copy(src, dst, cutover.identity(src, source), cutover.identity(dst, target, target=True),
                    {"heads": heads, "backup": str(backup)})

    try:
        migrate(args.backup_parent / "must-not-create")
    except ValueError as exc:
        assert "Target contains business data" in str(exc)
    else:
        raise AssertionError("A populated target must be rejected")

    with cutover.database(target, "diverge") as dst:
        dst.execute("UPDATE uav_track_points SET pixel_x=0.3")
    try:
        verify()
    except ValueError as exc:
        assert "Data differs in uav_track_points" in str(exc)
    else:
        raise AssertionError("A same-count one-ULP change must fail verification")
    print(f"CUTOVER_DRILL_PASSED tables={len(manifest['tables'])} sequences={len(manifest['sequences'])}")


if __name__ == "__main__":
    main()
