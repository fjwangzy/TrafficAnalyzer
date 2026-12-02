#!/usr/bin/env python3
"""Copy the native deployment's application database from local TimescaleDB to HighGo."""
import argparse
import asyncio
from contextlib import contextmanager
import fcntl
from graphlib import CycleError, TopologicalSorter
import hashlib
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import psycopg
from psycopg import sql
from dotenv import dotenv_values

LOG = logging.getLogger("traffic-db")
DB_KEYS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_SCHEMA", "DB_USER", "DB_PASSWORD", "DB_SSLMODE")
VERSION_TABLES = ("uav_alembic_version", "uav_replay_v2_alembic_version")
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
MASK = (1 << 256) - 1


def demand(condition, reason):
    if not condition:
        raise ValueError(reason)


def private_file(path):
    demand(path.is_file() and not path.is_symlink() and path.stat().st_mode & 0o077 == 0,
           f"Private file required (mode 600): {path}")
    return path


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            temporary.unlink(missing_ok=True)


def configured_target(path):
    values = dotenv_values(private_file(path), interpolate=False, encoding="utf-8")
    target = {key: values.get(key) for key in DB_KEYS}
    missing = [key for key, value in target.items() if not value]
    demand(not missing, f"Missing target settings: {', '.join(missing)}")
    demand(re.fullmatch(r"[A-Za-z0-9.:-]+", target["DB_HOST"]) and target["DB_HOST"].lower()
           not in {"localhost", "road9"}, "DB_HOST must identify the external HighGo server")
    try:
        address = ipaddress.ip_address(target["DB_HOST"])
    except ValueError:
        pass
    else:
        demand(not (address.is_loopback or address.is_unspecified or address.is_link_local),
               "DB_HOST must identify the external HighGo server")
    demand(target["DB_PORT"].isdigit() and 1 <= int(target["DB_PORT"]) <= 65535, "Invalid HighGo port")
    demand(TOKEN.fullmatch(target["DB_NAME"]) and target["DB_NAME"].lower() not in
           {"road9", "postgres", "template0", "template1"}, "Use the DBA-provisioned production database")
    schema = target["DB_SCHEMA"]
    demand(TOKEN.fullmatch(schema) and not schema.lower().startswith("pg_") and schema.lower() not in
           {"public", "information_schema"}, "Use the DBA-provisioned application schema")
    demand(target["DB_SSLMODE"] in {"disable", "prefer", "require", "verify-ca", "verify-full"},
           "Invalid target DB_SSLMODE")
    demand(values.get("DB_TIMESCALE_REQUIRED", "false").lower() == "false",
           "This tool targets HighGo in ordinary-table mode (DB_TIMESCALE_REQUIRED=false)")
    return target | {"DB_DRIVER": "psycopg", "DB_TIMESCALE_REQUIRED": "false", "DB_AUTO_MIGRATE": "false"}


def endpoint(config):
    return {key: config[key] for key in DB_KEYS if key != "DB_PASSWORD"}


@contextmanager
def database(config, label, *, readonly=False):
    try:
        connection = psycopg.connect(host=config["DB_HOST"], port=config["DB_PORT"],
                                     dbname=config["DB_NAME"], user=config["DB_USER"],
                                     password=config["DB_PASSWORD"], sslmode=config.get("DB_SSLMODE", "prefer"),
                                     connect_timeout=8, application_name="traffic-db-" + label,
                                     client_encoding="UTF8")
    except psycopg.OperationalError as exc:
        raise ValueError(f"{label} database connection failed (SQLSTATE {exc.sqlstate or 'unavailable'})") from None
    with connection:
        # A read-write migration takes table locks before reading data. Read committed
        # sees even transactions that happened to commit while we waited for those locks.
        if readonly:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for setting in ("lock_timeout='10s'", "statement_timeout=0", "DateStyle='ISO, YMD'",
                        "IntervalStyle='postgres'", "TimeZone='UTC'", "extra_float_digits=3",
                        "bytea_output='hex'", "row_security=off"):
            connection.execute("SET LOCAL " + setting)
        connection.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(config["DB_SCHEMA"])))
        yield connection


def identity(connection, config, *, target=False, require_timescale=True):
    version = connection.execute("SHOW server_version_num").fetchone()[0]
    database_name, schema, user, server_ip, port, writable = connection.execute(
        "SELECT current_database(), current_schema(), current_user, inet_server_addr()::text, "
        "inet_server_port(), NOT pg_is_in_recovery()").fetchone()
    demand((database_name, schema, user) == (config["DB_NAME"], config["DB_SCHEMA"], config["DB_USER"]),
           "Database, schema or role differs from configuration. Check the endpoint and schema USAGE.")
    demand(version.isascii() and version.isdecimal() and int(version) >= 100000,
           "Database kernel must expose PostgreSQL 10+ catalog capabilities")
    timescale = connection.execute("SELECT EXISTS (SELECT FROM pg_extension WHERE extname='timescaledb')").fetchone()[0]
    if target:
        demand(writable and not timescale, "HighGo target must be writable and use ordinary tables")
    elif require_timescale:
        demand(timescale, "The retained source is expected to be the local production TimescaleDB")
    return {"database": database_name, "schema": schema, "user": user, "address": server_ip,
            "port": port, "kernel": int(version), "timescale": timescale}


def inventory(connection, schema):
    objects = connection.execute(
        "SELECT relname, relkind FROM pg_class JOIN pg_namespace n ON n.oid=relnamespace "
        "WHERE nspname=%s AND left(relname,4)='uav_' ORDER BY relname", (schema,)).fetchall()
    unsupported = [name for name, kind in objects if kind not in ("r", "p", "S", "i", "I")]
    demand(not unsupported, f"Unsupported application relations: {', '.join(unsupported)}")
    tables = {name: [] for name, kind in objects if kind in ("r", "p") and name not in VERSION_TABLES}
    columns = connection.execute(
        "SELECT c.relname, a.attname, format_type(a.atttypid,a.atttypmod), a.attnotnull "
        "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_attribute a ON a.attrelid=c.oid "
        "WHERE n.nspname=%s AND c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped "
        "ORDER BY c.relname,a.attnum", (schema,)).fetchall()
    for table, name, datatype, not_null in columns:
        if table in tables:
            tables[table].append([name, datatype, not_null])
    sequences = {name for name, kind in objects if kind == "S"}
    found_versions = {name for name, kind in objects if kind == "r" and name in VERSION_TABLES}
    return tables, sequences, found_versions


def revisions(connection, schema, versions):
    return {table: [row[0] for row in connection.execute(
        sql.SQL("SELECT version_num FROM {}").format(sql.Identifier(schema, table))).fetchall()]
            for table in versions}


def installed(connection, schema, heads):
    data = inventory(connection, schema)
    demand(revisions(connection, schema, data[2]) == heads,
           "Both Alembic heads must match the installed native package")
    return data


def populated_tables(connection, schema, tables):
    return [table for table in tables if connection.execute(sql.SQL("SELECT EXISTS (SELECT FROM {})").format(
        sql.Identifier(schema, table))).fetchone()[0]]


def tables_empty(connection, schema, tables):
    occupied = populated_tables(connection, schema, tables)
    demand(not occupied, f"Target contains business data in {', '.join(occupied)}; no overwrite or merge is performed")


def copy_order(connection, schema, tables):
    dependencies = {table: set() for table in tables}
    for table, referenced_schema, referenced in connection.execute(
        "SELECT c.relname, pn.nspname, p.relname FROM pg_constraint f "
        "JOIN pg_class c ON c.oid=f.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
        "JOIN pg_class p ON p.oid=f.confrelid JOIN pg_namespace pn ON pn.oid=p.relnamespace "
        "WHERE f.contype='f' AND n.nspname=%s", (schema,)).fetchall():
        if table in dependencies and referenced != table:
            demand(referenced_schema == schema and referenced in dependencies,
                   f"Foreign key leaves the application table set: {table}")
            dependencies[table].add(referenced)
        elif table in dependencies:
            demand(referenced_schema == schema, f"Foreign key leaves the application table set: {table}")
    # The conflict review trigger enforces a reference which is absent from pg_constraint.
    if "uav_conflict_reviews" in tables:
        demand("uav_conflict_events" in tables, "Conflict event table is missing")
        dependencies["uav_conflict_reviews"].add("uav_conflict_events")
    try:
        return list(TopologicalSorter({table: sorted(parents) for table, parents in dependencies.items()}).static_order())
    except CycleError:
        raise ValueError("Cyclic foreign keys require a separate migration plan") from None


def lock_tables(connection, schema, tables, mode):
    names = sql.SQL(", ").join(sql.Identifier(schema, table) for table in sorted(tables))
    demand(bool(tables), "Application table set is empty")
    connection.execute(sql.SQL("LOCK TABLE {} IN " + mode + " MODE").format(names))


def check_missions(connection, schema):
    result = connection.execute(sql.SQL("SELECT EXISTS (SELECT FROM {} WHERE status IN ('starting','running'))")
                                .format(sql.Identifier(schema, "uav_missions"))).fetchone()[0]
    demand(not result, "Active missions remain; close them in the UI and let ingestion drain before stopping Platform")


def column_list(columns, *, fingerprint=False):
    projected = []
    for name, datatype, _ in columns:
        column = sql.Identifier(name)
        if fingerprint and datatype in ("real", "double precision"):
            send = "float4send" if datatype == "real" else "float8send"
            column = sql.SQL("encode(pg_catalog." + send + "({}), 'hex')").format(column)
        projected.append(column)
    return sql.SQL(", ").join(projected)


def copy_out(cursor, schema, table, columns, *, fingerprint=False):
    # SELECT traverses logical Timescale hypertables including compressed chunks.
    return cursor.copy(sql.SQL("COPY (SELECT {} FROM {}) TO STDOUT").format(
        column_list(columns, fingerprint=fingerprint), sql.Identifier(schema, table)))


def digest_table(connection, schema, table, columns):
    # COPY text escapes embedded newlines and libpq returns a complete row per read.
    # Sum SHA-256 row digests modulo 2^256 so physical row order is immaterial.
    count = total = 0
    with connection.cursor() as cursor, copy_out(cursor, schema, table, columns, fingerprint=True) as output:
        for row in output:
            total = (total + int.from_bytes(hashlib.sha256(row).digest(), "big")) & MASK
            count += 1
    return {"rows": count, "sha256_row_sum": f"{total:064x}"}


def export_table(connection, schema, table, columns, folder):
    demand(TOKEN.fullmatch(table), "Unexpected table name in backup")
    digest = hashlib.sha256()
    with (folder / (table + ".copy")).open("xb") as stream:
        with connection.cursor() as cursor, copy_out(cursor, schema, table, columns) as output:
            for row in output:
                stream.write(row)
                digest.update(row)
        stream.flush()
        os.fsync(stream.fileno())
    return digest.hexdigest()


def import_table(connection, schema, table, record, folder):
    columns = record["columns"]
    checksum = hashlib.sha256()
    command = sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(schema, table), column_list(columns))
    with private_file(folder / (table + ".copy")).open("rb") as stream:
        with connection.cursor() as cursor, cursor.copy(command) as importer:
            while block := stream.read(1024 * 1024):
                checksum.update(block)
                importer.write(block)
    demand(checksum.hexdigest() == record["backup_sha256"], f"Backup checksum mismatch: {table}")


def sequence_state(connection, schema, sequence):
    definition = connection.execute(
        "SELECT seqtypid::regtype::text,seqincrement,seqmin,seqmax,seqcache,seqcycle FROM pg_sequence "
        "WHERE seqrelid=to_regclass(%s)", (sql.Identifier(schema, sequence).as_string(connection),)).fetchone()
    last, called = connection.execute(sql.SQL("SELECT last_value,is_called FROM {}").format(
        sql.Identifier(schema, sequence))).fetchone()
    datatype, increment, minimum, maximum, cache, cycle = definition
    next_value = last + increment if called else last
    if cycle and not minimum <= next_value <= maximum:
        next_value = minimum if increment > 0 else maximum
    return {"definition": [datatype, increment, minimum, maximum, cache, cycle], "next": next_value}


def restore_sequences(connection, schema, sequences):
    for name, source in sequences.items():
        target = sequence_state(connection, schema, name)
        demand(target["definition"] == source["definition"], f"Sequence definition differs: {name}")
        _, _, minimum, maximum, _, _ = source["definition"]
        demand(minimum <= source["next"] <= maximum, f"Source sequence exhausted: {name}")
        connection.execute(sql.SQL("ALTER SEQUENCE {} RESTART WITH {}").format(
            sql.Identifier(schema, name), sql.Literal(source["next"])))


def compare(connection, schema, data, manifest):
    tables, sequences, _ = data
    records = manifest["tables"]
    demand(tables == {table: info["columns"] for table, info in records.items()}
           and sequences == set(manifest["sequences"]), "Application table, column or sequence inventory differs")
    for table, columns in tables.items():
        LOG.info("VERIFY_BEGIN table=%s", table)
        actual = digest_table(connection, schema, table, columns)
        demand(actual == records[table]["content"],
               f"Data differs in {table}: expected rows={records[table]['content']['rows']} actual={actual['rows']}")
        LOG.info("VERIFY_OK table=%s rows=%d", table, actual["rows"])
    for name in sequences:
        demand(sequence_state(connection, schema, name) == manifest["sequences"][name],
               f"Sequence state differs: {name}")


def migrate(source, source_id, source_schema, target, target_id, target_schema, heads, folder, *, reconcile=False):
    src = installed(source, source_schema, heads)
    dst = installed(target, target_schema, heads)
    demand(src == dst, "Source and target table, column or sequence inventories differ")
    tables, sequences, _ = src
    lock_tables(source, source_schema, tables, "SHARE")
    lock_tables(target, target_schema, tables, "ACCESS EXCLUSIVE")
    occupied = populated_tables(target, target_schema, tables) if reconcile else []
    if not occupied:
        tables_empty(target, target_schema, tables)
    check_missions(source, source_schema)
    order = copy_order(target, target_schema, tables)
    folder.mkdir(mode=0o700)
    records = {}
    for table, columns in tables.items():
        LOG.info("BACKUP_BEGIN table=%s", table)
        records[table] = {"columns": columns, "backup_sha256": export_table(source, source_schema, table, columns, folder),
                          "content": digest_table(source, source_schema, table, columns)}
    manifest = {"format": 1, "source": source_id, "target": target_id, "heads": heads, "tables": records,
                "sequences": {name: sequence_state(source, source_schema, name) for name in sorted(sequences)}}
    atomic_json(folder / "manifest.json", manifest)
    if occupied:
        compare(target, target_schema, dst, manifest)
        return
    for table in order:
        LOG.info("IMPORT_BEGIN table=%s", table)
        import_table(target, target_schema, table, records[table], folder)
    restore_sequences(target, target_schema, manifest["sequences"])
    compare(target, target_schema, dst, manifest)


def package_heads(root):
    from alembic.script import ScriptDirectory
    heads = {table: ScriptDirectory(str(root / "app/platform" / directory)).get_heads()
             for table, directory in zip(VERSION_TABLES, ("alembic", "alembic_replay_v2"))}
    demand(all(len(head) == 1 for head in heads.values()), "Package must contain both Alembic migration heads")
    return heads


def target_state(state, target):
    # Never let the native controller refresh DB_HOST from the retained Docker service.
    return state | {"database_service": None, "environment": state["environment"] | target}


def require_stopped(native, state):
    demand(not (native.owned_pid() or native.owned_children() or state["platform_running"]),
           "Stop Platform and its workers with ./traffic stop before this operation")
    old = state.get("previous_native")
    if old:
        path = Path(old) / "state/pid.json"
        demand(not (path.is_file() and native.alive(json.loads(path.read_text()))),
               "A previous native Platform is still running")


def initialize_schema():
    # Explicit DDL only. The normal init-db also seeds users and SourceProfiles.
    from app.core.database import _run_alembic_upgrade, _run_replay_v2_alembic_upgrade, validate_database, close_db

    async def validate():
        try:
            await validate_database()
        finally:
            await close_db()

    _run_alembic_upgrade()
    _run_replay_v2_alembic_upgrade()
    asyncio.run(validate())


def check_target_preparation(connection, schema, heads):
    tables, _, versions = inventory(connection, schema)
    current = revisions(connection, schema, versions)
    demand(all(rows == heads[table] for table, rows in current.items()), "Target has a different Alembic revision")
    demand(not tables or VERSION_TABLES[0] in current, "Target contains unversioned application tables")
    tables_empty(connection, schema, tables)
    if current != heads:
        allowed = connection.execute("SELECT has_schema_privilege(current_user,current_schema(),'CREATE')").fetchone()[0]
        demand(allowed, "DBA must grant CREATE on the target schema for explicit preparation")
    return current


def prepare_target(native, candidate, target, schema, heads, source_inventory):
    # Guard against another cutover tool on a second host preparing the same schema.
    with database(target, "highgo-prepare") as connection:
        identity(connection, target, target=True)
        connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 17883)", (schema,))
        if check_target_preparation(connection, schema, heads) != heads:
            log = native.STATE / "highgo-prepare.log"
            with log.open("ab") as output:
                result = subprocess.run([str(native.ROOT / "bin/python3"), str(Path(__file__).resolve()), "--init-schema"],
                                        cwd=native.ROOT / "app/platform", env=native.environment(candidate),
                                        stdout=output, stderr=subprocess.STDOUT)
            demand(result.returncode == 0, f"HighGo schema preparation failed. See private log {log}")
    with database(target, "highgo-verify-schema", readonly=True) as connection:
        demand(installed(connection, schema, heads) == source_inventory, "Prepared HighGo schema differs from the source")


def read_manifest(source_id, target_id, heads, folder):
    manifest = json.loads(private_file(folder / "manifest.json").read_text())
    demand(manifest["format"] == 1 and manifest["source"] == source_id and manifest["target"] == target_id
           and manifest["heads"] == heads, "Backup does not match this source, target and package")
    for table, record in manifest["tables"].items():
        demand(TOKEN.fullmatch(table), "Unexpected table name in backup")
        with private_file(folder / (table + ".copy")).open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        demand(checksum == record["backup_sha256"], f"Backup checksum mismatch: {table}")
    return manifest


def verify(source, source_id, source_schema, target, target_id, target_schema, heads, folder):
    manifest = read_manifest(source_id, target_id, heads, folder)
    compare(source, source_schema, installed(source, source_schema, heads), manifest)
    compare(target, target_schema, installed(target, target_schema, heads), manifest)
    return manifest


def start_target(native, candidate, *, preflight_done=False):
    if native.owned_pid() and native.ready(candidate):
        native.console_ready(candidate)
        return
    require_stopped(native, candidate)
    if not preflight_done:
        native.check_port(candidate)
        native.logged(candidate, "preflight", "runtime_check.py")
    try:
        native.launch(candidate)
        native.console_ready(candidate)
    except BaseException:
        native.stop()
        raise


def operate(native, args):
    state = json.loads(private_file(native.STATE / "site.json").read_text())
    native.check_baseline()
    native.refresh(state)
    demand(state["phase"] == "native", "Run from the currently deployed native Platform package")
    deployment = Path(state["deployment_root"])
    target = configured_target(args.highgo_env or deployment / ".env.hg")
    candidate = target_state(state, target)
    active = state.get("database_cutover")
    if active:
        demand(args.command == "switch" and endpoint(state["environment"]) == endpoint(target)
               and state["environment"]["DB_PASSWORD"] == target["DB_PASSWORD"],
               "HighGo configuration is already active. Use ./traffic check for runtime checks or repeat switch to finish startup.")
        start_target(native, candidate)
        LOG.info("SUCCEEDED action=switch target=highgo")
        return

    demand(state["database_service"] == "road9", "Expected the retained local Docker road9 database")
    source = state["environment"]
    demand(source.get("DEPLOYMENT_MODE") == "production" and source["DB_NAME"].lower() != "road9"
           and source["DB_SCHEMA"].lower() != "public",
           "Source must be the production application database and schema")
    log_path = args.backup_dir or native.STATE / "highgo-backup"
    folder = log_path.resolve()
    demand(args.backup_dir is None or args.backup_dir.is_absolute(), "Backup directory must be an absolute path")
    if folder.exists():
        demand(folder.is_dir() and folder.stat().st_mode & 0o077 == 0, "Backup directory must be private (mode 700)")
    source_schema, target_schema = source["DB_SCHEMA"], target["DB_SCHEMA"]
    heads = package_heads(native.ROOT)
    from deploy.intranet.runtime_check import check_libraries
    check_libraries()

    if args.command in {"migrate", "verify", "switch"}:
        require_stopped(native, state)
    if args.command == "migrate":
        demand(not folder.exists(), "Use a new backup directory; an earlier snapshot will be retained")
    LOG.info("BEGIN action=%s target=%s:%s database=%s schema=%s", args.command, target["DB_HOST"],
             target["DB_PORT"], target["DB_NAME"], target_schema)

    readonly = args.command != "migrate"
    with database(source, "local", readonly=readonly) as src, database(target, "highgo", readonly=readonly) as dst:
        source_id = identity(src, source)
        target_id = identity(dst, target, target=True)
        demand((source_id["address"], source_id["port"]) != (target_id["address"], target_id["port"]),
               "Source and target resolve to the same database server")
        source_id["endpoint"], target_id["endpoint"] = endpoint(source | {"DB_SSLMODE": source.get("DB_SSLMODE", "prefer")}), endpoint(target)
        source_inventory = installed(src, source_schema, heads)
        if args.command in {"check", "prepare"}:
            current = check_target_preparation(dst, target_schema, heads)
            if current == heads:
                demand(installed(dst, target_schema, heads) == source_inventory, "HighGo schema differs from the source")
            LOG.info("PREFLIGHT_OK source_kernel=%s target_kernel=%s target_heads=%s", source_id["kernel"], target_id["kernel"], current)
        elif args.command == "migrate":
            migrate(src, source_id, source_schema, dst, target_id, target_schema, heads, folder)
        else:
            manifest = verify(src, source_id, source_schema, dst, target_id, target_schema, heads, folder)

    if args.command == "prepare":
        prepare_target(native, candidate, target, target_schema, heads, source_inventory)
    if args.command == "switch":
        native.check_runtime_permissions(candidate)
        native.check_port(candidate)
        native.logged(candidate, "preflight", "runtime_check.py")
        snapshot = native.STATE / "site.pre-highgo.json"
        if not snapshot.exists():
            atomic_json(snapshot, state)
        # Preserve the original snapshot; prevent the old launcher from reactivating
        # an application on the now stale local PG if a later native restart fails.
        candidate.update(database_cutover={"backup": str(folder), "target": manifest["target"]},
                         previous_platform_running=False, previous_native_running=False)
        atomic_json(native.STATE / "site.json", candidate)
        LOG.info("CONFIG_SWITCHED target=highgo; keep local PG stopped for application writes")
        start_target(native, candidate, preflight_done=True)
    LOG.info("SUCCEEDED action=%s%s", args.command, f" backup={folder}" if args.command in {"migrate", "verify", "switch"} else "")


def main():
    if sys.argv[1:] == ["--init-schema"]:
        initialize_schema()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_root", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("command", choices=("check", "prepare", "migrate", "verify", "switch"))
    parser.add_argument("--highgo-env", type=Path, help="Private connection file, defaults to deployment .env.hg")
    parser.add_argument("--backup-dir", type=Path, help="New private backup directory, defaults to native state/highgo-backup")
    args = parser.parse_args()
    root = args.native_root.resolve(strict=True)
    sys.path.insert(0, str(root))
    import native_platform as native

    demand(native.ROOT == root, "Native package directory mismatch")
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    with (native.STATE / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        operate(native, args)


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error as exc:
        LOG.error("Database operation failed (%s, SQLSTATE %s); see the preceding stage", type(exc).__name__, exc.sqlstate)
        sys.exit(1)
    except (ValueError, OSError, RuntimeError) as exc:
        LOG.error("%s", exc)
        sys.exit(1)
