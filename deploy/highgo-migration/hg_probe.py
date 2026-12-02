"""Read-only database probe shared by the host tool and the offline image."""
import json
import os
from pathlib import Path

import psycopg
from psycopg import pq, sql

from highgo_cutover import configured_target, inventory, revisions


def failure_code(error):
    state = error.sqlstate or ""
    message = str(error).lower()
    if state.startswith("28") or any(term in message for term in
            ("password authentication", "pg_hba.conf", "authentication", "no password", "sm3")):
        return "HG_AUTH"
    if state == "3D000" or ("database" in message and "does not exist" in message):
        return "HG_DATABASE"
    if any(term in message for term in ("ssl", "certificate", "tls")):
        return "HG_TLS"
    return "HG_NETWORK"


def probe(config):
    directory = Path(os.environ["HIGHGO_LIBRARY_DIR"]).resolve()
    mapped = {Path(line.split()[-1]).resolve() for line in Path("/proc/self/maps").read_text().splitlines()
              if "/libpq.so" in line}
    if pq.__impl__ != "python" or mapped != {(directory / "libpq.so.5").resolve()}:
        return {"status": "HG_DRIVER", "connected": False}
    schema = config["DB_SCHEMA"]
    try:
        connection = psycopg.connect(host=config["DB_HOST"], port=config["DB_PORT"], dbname=config["DB_NAME"],
                                     user=config["DB_USER"], password=config["DB_PASSWORD"], sslmode=config["DB_SSLMODE"],
                                     connect_timeout=8, application_name="traffic-db-hg-check")
    except psycopg.OperationalError as exc:
        return {"status": failure_code(exc), "connected": False}
    with connection:
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout='15s'")
        connection.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(schema)))
        database, user, selected, search_path, writable, kernel = connection.execute(
            "SELECT current_database(), current_user, current_schema(), current_setting('search_path'), "
            "NOT pg_is_in_recovery() AND current_setting('default_transaction_read_only') = 'off', "
            "current_setting('server_version_num')").fetchone()
        namespace = connection.execute(
            "SELECT has_schema_privilege(oid,'USAGE'), has_schema_privilege(oid,'CREATE') "
            "FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone()
        extensions = dict(connection.execute("SELECT extname,extversion FROM pg_extension ORDER BY extname").fetchall())
        report = {"status": "HG_READY", "connected": True, "database": database, "role": user, "schema": schema,
                  "selected_schema": selected, "search_path": search_path, "kernel": kernel, "writable_primary": writable,
                  "schema_exists": namespace is not None, "usage": bool(namespace and namespace[0]),
                  "can_create": bool(namespace and namespace[1]), "extensions": extensions, "libpq": pq.version()}
        if (database, user) != (config["DB_NAME"], config["DB_USER"]):
            return report | {"status": "HG_IDENTITY"}
        if not namespace or not namespace[0] or selected != schema:
            return report | {"status": "HG_SCHEMA"}
        tables, sequences, versions = inventory(connection, schema)
        report["revisions"] = revisions(connection, schema, versions)
        occupied, denied = [], []
        for table in (*tables, *versions):
            relation = sql.Identifier(schema, table).as_string(connection)
            allowed = connection.execute(
                "SELECT has_table_privilege(%s,'SELECT'), has_table_privilege(%s,'INSERT') "
                "AND has_table_privilege(%s,'UPDATE') AND has_table_privilege(%s,'DELETE')", (relation,) * 4).fetchone()
            if not all(allowed):
                denied.append(table)
            if allowed[0] and table in tables and connection.execute(
                    sql.SQL("SELECT EXISTS (SELECT FROM {})").format(sql.Identifier(schema, table))).fetchone()[0]:
                occupied.append(table)
        for name in sequences:
            relation = sql.Identifier(schema, name).as_string(connection)
            if not all(connection.execute("SELECT has_sequence_privilege(%s,'SELECT'),has_sequence_privilege(%s,'USAGE')",
                                          (relation, relation)).fetchone()):
                denied.append(name)
        report.update(tables_with_rows=occupied, insufficient_object_privileges=denied)
        if not kernel.isdecimal() or int(kernel) < 100000 or not writable or "timescaledb" in extensions:
            report["status"] = "HG_COMPATIBILITY"
        elif denied or (not versions and not report["can_create"]):
            report["status"] = "HG_PERMISSION"
        elif occupied:
            report["status"] = "HG_RECONCILE"
        return report


def run_probe(path):
    try:
        report = probe(configured_target(path))
    except psycopg.errors.InsufficientPrivilege:
        report = {"status": "HG_PERMISSION", "connected": True}
    except psycopg.Error as exc:
        report = {"status": "HG_QUERY", "connected": True, "sqlstate": exc.sqlstate}
    except (ValueError, OSError, KeyError):
        report = {"status": "HG_CONFIG", "connected": False}
    print(json.dumps(report, sort_keys=True, ensure_ascii=False))
    return 0 if report["status"] in {"HG_READY", "HG_RECONCILE"} else 1


if __name__ == "__main__":
    import sys
    sys.exit(run_probe(Path(sys.argv[1])))
