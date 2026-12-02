"""Operate a HighGo cutover using the actual production Platform release."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import logging
import os
from pathlib import Path
import subprocess
import time

import psycopg
from psycopg import sql

import highgo_cutover as db
from hg_probe import probe
from site_discovery import (compose_env, compose_service, discover, docker_inventory,
                            host_processes, run, running, verify_compose, labels)

LOG = logging.getLogger("traffic-db")
WORKER = """
import asyncio, json, os, sys
action, target = json.load(sys.stdin)
os.environ.update(target)
from app.core.config import settings
from app.core import database
if action == "heads":
    print(json.dumps([database._alembic_head(), database._replay_v2_alembic_head()]))
elif action == "probe":
    from sqlalchemy import text
    from psycopg import pq
    from pathlib import Path
    assert settings.db_driver == "psycopg" and pq.__impl__ == "python"
    library = (Path(os.environ.get("HIGHGO_LIBRARY_DIR", "/opt/highgo/lib")) / "libpq.so.5").resolve()
    mapped = {Path(line.split()[-1]).resolve() for line in Path("/proc/self/maps").read_text().splitlines()
              if "/libpq.so" in line}
    assert mapped == {library}
    async def probe():
        try:
            async with database.engine.connect() as conn:
                await conn.execute(text("SET TRANSACTION READ ONLY"))
                identity = (await conn.execute(text("SELECT current_database(), current_schema(), current_user, "
                     "inet_server_addr()::text, inet_server_port()"))).one()
                assert tuple(identity)[:3] == (settings.db_name, settings.db_schema, settings.db_user)
                print(json.dumps(list(identity)))
        finally:
            await database.close_db()
    asyncio.run(probe())
elif action == "prepare":
    database._run_alembic_upgrade()
    database._run_replay_v2_alembic_upgrade()
    asyncio.run(database.validate_database())
"""


def read_json(path):
    return json.loads(db.private_file(path).read_text())


def ready_report(config):
    report = probe(config)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True), flush=True)
    db.demand(report["status"] in {"HG_READY", "HG_RECONCILE"}, "HighGo readiness failed")
    return report


def native_state(site):
    return Path(site["root"]) / "state/site.json"


def native_environment(state):
    return {key: value for key, value in os.environ.items()
            if key in {"PATH", "HOME", "LANG", "LC_ALL", "TZ"}} | state["environment"]


def worker(site, workspace, action, target=None, *, active=False):
    if site["kind"] == "compose":
        command = (["docker", "exec", "-i", site["container"]] if active else
                   site["compose"] + ["run", "--rm", "-T", "--no-deps", "--pull", "never", "--entrypoint", "python3", "platform"])
        if active:
            command += ["python3"]
        env, cwd = compose_env(site), None
    else:
        root = Path(site["root"])
        command, cwd = [str(root / "bin/python3")], root / "app/platform"
        env = native_environment(read_json(native_state(site)))
    payload = json.dumps([action, target or {}])
    if action == "prepare":
        with (workspace / "prepare.log").open("a") as log:
            run(command + ["-c", WORKER], env=env, cwd=cwd, data=payload, timeout=None, log=log)
    else:
        result = run(command + ["-c", WORKER], env=env, cwd=cwd, data=payload)
        return json.loads(result.splitlines()[-1])


def bind_source(site):
    return site["source"] | {"DB_HOST": site["source_address"]}


@contextmanager
def paired(site, target, *, readonly=True):
    source = bind_source(site)
    with db.database(source, "local", readonly=readonly) as src, db.database(target, "highgo", readonly=readonly) as dst:
        source_id = db.identity(src, source, require_timescale=False)
        target_id = db.identity(dst, target, target=True)
        db.demand((source_id["address"], source_id["port"]) != (target_id["address"], target_id["port"]),
                  "Source and target resolve to the same server")
        source_id["endpoint"], target_id["endpoint"] = db.endpoint(source), db.endpoint(target)
        yield src, dst, source_id, target_id


def native_candidate(site, target, manifest):
    state = read_json(native_state(site))
    state["environment"].update(target)
    state.update(database_service=None, database_address=target["DB_HOST"], bundled_database=False,
                 previous_platform_running=False, previous_native_running=False,
                 database_cutover={"target": manifest["target"], "backup": site["backup"]})
    if site["kind"] == "traffic":
        state["phase"] = "native"
    return state


def compose_override(site, workspace, target):
    base = compose_service(site)
    override = workspace / "compose-highgo.json"
    db.atomic_json(override, {"services": {"platform": {"environment": {
        key: value.replace("$", "$$") for key, value in target.items()
    }}}})
    resolved = compose_service(site, override)
    expected = base | {"environment": base["environment"] | target}
    db.demand(resolved == expected, "Compose override changed more than Platform database settings")
    return override


def up_platform(site, workspace, target, manifest, *, launch):
    if site["kind"] == "compose":
        items = [item for item in docker_inventory()
                 if labels(item).get("com.docker.compose.project") == site["project"]
                 and labels(item).get("com.docker.compose.service") == "platform"
                 and labels(item).get("com.docker.compose.oneoff", "").lower() != "true"]
        db.demand(len(items) == 1 and items[0]["Image"] == site["image"],
                  "Retained Compose Platform or image changed")
        if items[0]["Id"] == site["container"]:
            verify_compose(site, items[0])
        override = compose_override(site, workspace, target)
        command = site["compose"] + ["-f", str(override)]
        if not launch:
            with (workspace / "preflight.log").open("a") as log:
                run(command + ["run", "--rm", "-T", "--no-deps", "--pull", "never", "--entrypoint", "python3", "platform",
                               "/app/deploy/intranet/run_logged.py", "preflight", "python3",
                               "/app/deploy/intranet/runtime_check.py"], env=compose_env(site), timeout=None, log=log)
        else:
            with (workspace / "launch.log").open("a") as log:
                run(command + ["up", "-d", "--no-deps", "--pull", "never", "platform"],
                    env=compose_env(site), log=log)
        return

    root = Path(site["root"])
    candidate = native_candidate(site, target, manifest)
    if not launch:
        with (workspace / "preflight.log").open("a") as log:
            run([str(root / "bin/python3"), str(root / "app/deploy/intranet/run_logged.py"), "preflight",
                 str(root / "bin/python3"), str(root / "app/deploy/intranet/runtime_check.py")],
                cwd=root / "app", env=native_environment(candidate), timeout=None, log=log)
    else:
        backup = workspace / "native-site-before.json"
        if not backup.exists():
            db.atomic_json(backup, read_json(native_state(site)))
        db.atomic_json(native_state(site), candidate)
        with (workspace / "launch.log").open("a") as log:
            subprocess.Popen([str(root / site["kind"]), "run"], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True)


def require_stopped(site):
    candidates = [item for item in docker_inventory() if running(item, "platform")]
    workers = list(host_processes())
    db.demand(not candidates and not workers, "A Platform is still running. Check Console and stop the active writer.")
    if site["kind"] != "compose":
        # The application may have stopped listening before the native supervisor exits.
        directory = native_state(site).parent
        path = directory / "run.lock"
        with path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owners = {os.fsencode("TRAFFIC_NATIVE_OWNER=" + site["root"])}
        for process in Path("/proc").glob("[0-9]*"):
            try:
                command = (process / "cmdline").read_bytes()
                if b"main_optimized.py" not in command:
                    continue
                cwd = (process / "cwd").resolve()
                env = set((process / "environ").read_bytes().split(b"\0"))
                db.demand(not (cwd.is_relative_to(site["root"]) or env & owners), "A native detector is still running")
            except (FileNotFoundError, ProcessLookupError):
                continue


@contextmanager
def platform_control(site):
    if site["kind"] == "compose":
        yield
    else:
        with (native_state(site).parent / "control.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


def stop_platform(site):
    active = discover()
    db.demand(all(active[key] == site[key] for key in
                  ("kind", "deployment", "project", "source", "source_address", "console", "upstream")),
              "Active deployment changed since inspect")
    if site["kind"] == "compose":
        db.demand(active["container"] == site["container"], "Docker Platform changed since inspect")
        run(site["compose"] + ["stop", "-t", "120", "platform"], env=compose_env(site), timeout=150)
    else:
        db.demand(active["root"] == site["root"], "Native Platform changed since inspect")
        run([str(Path(site["root"]) / site["kind"]), "stop"], timeout=180)


def resume_copy(src, dst, source_id, target_id, site):
    source_schema, target_schema = source_id["schema"], target_id["schema"]
    heads, folder = site["heads"], Path(site["backup"])
    manifest = db.read_manifest(source_id, target_id, heads, folder)
    src_inventory = db.installed(src, source_schema, heads)
    dst_inventory = db.installed(dst, target_schema, heads)
    db.lock_tables(src, source_schema, src_inventory[0], "SHARE")
    db.lock_tables(dst, target_schema, dst_inventory[0], "ACCESS EXCLUSIVE")
    db.check_missions(src, source_schema)
    db.compare(src, source_schema, src_inventory, manifest)
    db.demand(src_inventory == dst_inventory, "Source and target inventories differ")
    if not db.populated_tables(dst, target_schema, dst_inventory[0]):
        for table in db.copy_order(dst, target_schema, dst_inventory[0]):
            db.import_table(dst, target_schema, table, manifest["tables"][table], folder)
        db.restore_sequences(dst, target_schema, manifest["sequences"])
    db.compare(dst, target_schema, dst_inventory, manifest)


def verify_cutover(site, target):
    with paired(site, target) as (src, dst, source_id, target_id):
        return db.verify(src, source_id, source_id["schema"], dst, target_id, target_id["schema"],
                         site["heads"], Path(site["backup"]))


def wait_live(site, target, workspace):
    end = time.monotonic() + 120
    while time.monotonic() < end:
        try:
            result = run(["docker", "exec", site["console"], "wget", "-q", "-O", "-",
                          "http://127.0.0.1:8080/ready"], timeout=5)
            if json.loads(result).get("status") == "ready":
                active = discover()
                db.demand(all(active[key] == site[key] for key in ("kind", "project", "deployment", "console")),
                          "Console reached an unexpected Platform")
                db.demand(active["source"] == db.endpoint(target) | {"DB_PASSWORD": target["DB_PASSWORD"]},
                          "Ready Platform is configured for a different database")
                observed = worker(active, workspace, "probe", active=True)
                expected = read_json(Path(site["backup"]) / "manifest.json")["target"]
                db.demand(observed == [expected[key] for key in ("database", "schema", "user", "address", "port")],
                          "Ready Platform connects to an unexpected database server")
                return active
        except (ValueError, subprocess.TimeoutExpired):
            time.sleep(2)
    raise ValueError("Platform or Console readiness failed; see the private launch log and Platform logs")


def accept(site, target, workspace, args):
    db.demand(site["stage"] in {"serving-highgo", "accepted"}, "Complete switch before acceptance")
    wait_live(site, target, workspace)
    db.demand(bool(args.mission_id), "Provide the ID of a short task created through Console after switch")
    with db.database(target, "accept", readonly=True) as connection:
        result = connection.execute("SELECT status, created_at >= %s FROM uav_missions WHERE id=%s",
                                    (site["launch_time"], args.mission_id)).fetchone()
        db.demand(result and result[1] and result[0] in {"completed", "stopped", "interrupted"},
                  "The new mission is absent from HighGo or has not finished")
        tables = db.inventory(connection, target["DB_SCHEMA"])[0]
        data_tables = [name for name in ("uav_replay_v2_track_points", "uav_track_points")
                       if any(column[0] == "mission_id" for column in tables.get(name, []))]
        has_points = any(connection.execute(sql.SQL("SELECT EXISTS (SELECT FROM {} WHERE mission_id=%s)")
                                            .format(sql.Identifier(name)), (args.mission_id,)).fetchone()[0]
                         for name in data_tables)
        db.demand(has_points, "HighGo has no persisted points for the new mission")
        if args.historical_mission_id:
            old = connection.execute("SELECT created_at < %s FROM uav_missions WHERE id=%s",
                                     (site["launch_time"], args.historical_mission_id)).fetchone()
            db.demand(old and old[0], "Historical mission is missing from HighGo")


def inspect_site(workspace, args):
    site = discover()
    target_file = args.highgo_env or Path(site["deployment"]) / ".env.hg"
    db.demand(target_file.is_absolute(), "Use an absolute HighGo env path")
    target = db.configured_target(target_file)
    if args.ssl_root_cert:
        db.demand(args.ssl_root_cert.is_absolute() and args.ssl_root_cert.is_file(), "Use an absolute TLS CA file path")
        os.environ["PGSSLROOTCERT"] = str(args.ssl_root_cert)
    ready_report(target)
    heads = dict(zip(db.VERSION_TABLES, ([revision] for revision in worker(site, workspace, "heads", active=True))))
    target_endpoint = worker(site, workspace, "probe", target, active=True)
    old_backup = Path(site["root"]) / "state/highgo-backup" if site["kind"] != "compose" else None
    backup = args.backup_dir or (old_backup if old_backup and (old_backup / "manifest.json").is_file()
                                 else workspace / "backup")
    db.demand(backup.is_absolute(), "Use an absolute backup path")
    site.update(heads=heads, target_file=str(target_file), target=db.endpoint(target), backup=str(backup),
                ssl_root_cert=str(args.ssl_root_cert) if args.ssl_root_cert else None,
                stage="inspected")
    with paired(site, target) as (src, _, source_id, target_id):
        db.installed(src, source_id["schema"], heads)
        expected = [target_id[key] for key in ("database", "schema", "user", "address", "port")]
        db.demand(target_endpoint == expected, "Platform route reaches a different HighGo server")
    db.atomic_json(workspace / "site.json", site)
    print(json.dumps({key: site[key] for key in ("kind", "deployment", "project", "upstream", "heads", "backup")},
                     ensure_ascii=False))


def operate(workspace, args):
    path = workspace / "site.json"
    if args.command == "inspect":
        db.demand(not path.exists(), "Workspace already has a deployment receipt; use it or choose a new workspace")
        inspect_site(workspace, args)
        return
    site = read_json(path)
    stage = site["stage"]
    if args.command == "restore-source":
        db.demand(stage in {"prepared", "stopping-source", "migrated", "verified"},
                  "Source restart is available only before Platform may have written to HighGo")
        require_stopped(site)
        if site["kind"] == "compose":
            run(["docker", "start", site["container"]])
        else:
            run([str(Path(site["root"]) / site["kind"]), "start"], timeout=240)
        site["stage"] = "source-restored"
        db.atomic_json(path, site)
        print("SOURCE_PLATFORM_RESTARTED")
        return
    db.demand(stage != "source-restored", "After restarting the source, begin a fresh cutover workspace")
    target = db.configured_target(Path(site["target_file"]))
    if site.get("ssl_root_cert"):
        os.environ["PGSSLROOTCERT"] = site["ssl_root_cert"]
    db.demand(db.endpoint(target) == site["target"], "HighGo endpoint changed since inspect")
    ready_report(target)
    if args.command == "accept":
        accept(site, target, workspace, args)
        site["stage"] = "accepted"
        db.atomic_json(path, site)
        print("HG_CUTOVER_ACCEPTED")
        return
    if args.command == "switch" and stage in {"launching-highgo", "serving-highgo", "accepted"}:
        try:
            live = discover()
        except ValueError:
            with platform_control(site):
                require_stopped(site)
                up_platform(site, workspace, target, read_json(Path(site["backup"]) / "manifest.json"), launch=True)
        else:
            db.demand(live["source"] == db.endpoint(target) | {"DB_PASSWORD": target["DB_PASSWORD"]},
                      "The running Platform is not configured for this cutover")
        wait_live(site, target, workspace)
        if stage != "accepted":
            site["stage"] = "serving-highgo"
            db.atomic_json(path, site)
        print("HG_PLATFORM_READY")
        return
    db.demand(stage not in {"launching-highgo", "serving-highgo", "accepted"},
              "HighGo may have received writes; use switch to resume or accept to verify production")
    if args.command == "prepare":
        db.demand(stage in {"inspected", "prepared"}, "Schema preparation precedes the data migration")
        with paired(site, target, readonly=False) as (src, dst, source_id, target_id):
            schema = target_id["schema"]
            dst.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 17883)", (schema,))
            tables, _, versions = db.inventory(dst, schema)
            current = db.revisions(dst, schema, versions)
            if current != site["heads"]:
                db.check_target_preparation(dst, schema, site["heads"])
                worker(site, workspace, "prepare", target)
            db.demand(db.installed(src, source_id["schema"], site["heads"]) == db.installed(dst, schema, site["heads"]),
                      "Prepared target inventory differs from the source")
        site["stage"] = "prepared"
    elif args.command == "migrate":
        db.demand(stage in {"prepared", "stopping-source", "migrated"}, "Complete prepare before migration")
        if stage == "prepared":
            db.demand(args.drained, "Finish work and confirm Kafka/archives have drained with --drained")
            with db.database(bind_source(site), "before-stop", readonly=True) as source:
                db.check_missions(source, site["source"]["DB_SCHEMA"])
            site["stage"] = "stopping-source"
            db.atomic_json(path, site)
            stop_platform(site)
        elif args.drained and stage == "stopping-source":
            # Retry a stop that was interrupted after recording intent.
            if any(running(item, "platform") for item in docker_inventory()) or list(host_processes()):
                stop_platform(site)
        with platform_control(site):
            require_stopped(site)
            if args.backup_dir:
                db.demand(args.backup_dir.is_absolute() and not (Path(site["backup"]) / "manifest.json").exists(),
                          "Use a new absolute backup path only when the previous manifest is absent")
                site["backup"] = str(args.backup_dir)
                db.atomic_json(path, site)
            folder = Path(site["backup"])
            with paired(site, target, readonly=False) as (src, dst, source_id, target_id):
                if (folder / "manifest.json").exists():
                    resume_copy(src, dst, source_id, target_id, site)
                else:
                    db.demand(not folder.exists(), "Partial backup has no manifest; preserve it and select a new backup path")
                    db.migrate(src, source_id, source_id["schema"], dst, target_id, target_id["schema"],
                               site["heads"], folder, reconcile=True)
        site["stage"] = "migrated"
    elif args.command == "verify":
        with platform_control(site):
            require_stopped(site)
            verify_cutover(site, target)
        site["stage"] = "verified"
    elif args.command == "switch":
        with platform_control(site):
            require_stopped(site)
            manifest = verify_cutover(site, target)
            up_platform(site, workspace, target, manifest, launch=False)
            # Persist before the earliest point at which any target process could write.
            site.update(stage="launching-highgo", launch_time=datetime.now(timezone.utc).isoformat())
            db.atomic_json(path, site)
            up_platform(site, workspace, target, manifest, launch=True)
        wait_live(site, target, workspace)
        site["stage"] = "serving-highgo"
        print("HG_PLATFORM_READY")
    db.atomic_json(path, site)
    print(f"SUCCEEDED {args.command} stage={site['stage']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "prepare", "migrate", "verify", "switch", "accept", "restore-source"))
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--highgo-env", type=Path)
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--ssl-root-cert", type=Path, help="Host trust root for inspect and subsequent checks")
    parser.add_argument("--drained", action="store_true")
    parser.add_argument("--mission-id")
    parser.add_argument("--historical-mission-id")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        workspace = args.workspace
        db.demand(workspace.is_absolute() and not workspace.is_symlink(), "Use an absolute private workspace directory")
        if args.command == "inspect":
            workspace.mkdir(mode=0o700, exist_ok=True)
        db.demand(workspace.is_dir() and workspace.stat().st_mode & 0o077 == 0, "Workspace must have mode 700")
        with (workspace / "control.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.command == "inspect":
                operate(workspace, args)
            else:
                # Serialize operations across separate workspaces for this deployment.
                site = read_json(workspace / "site.json")
                env_path = Path(site["deployment"]) / ".env"
                with db.private_file(env_path).open("rb") as deployment_lock:
                    fcntl.flock(deployment_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    operate(workspace, args)
    except psycopg.Error as exc:
        parser.exit(1, f"Database operation failed ({type(exc).__name__}, SQLSTATE {exc.sqlstate})\n")
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
