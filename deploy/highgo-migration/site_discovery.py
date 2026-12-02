"""Locate the Platform actually serving the production Console."""
import json
import os
from pathlib import Path
import re
import subprocess

from highgo_cutover import DB_KEYS, demand, private_file


def run(command, *, env=None, cwd=None, data=None, timeout=90, log=None):
    result = subprocess.run(command, input=data, text=True, stdout=subprocess.PIPE if log is None else log,
                            stderr=subprocess.PIPE if log is None else subprocess.STDOUT,
                            env=env, cwd=cwd, timeout=timeout)
    # Commands can return effective credentials. Only the caller may interpret stdout.
    if result.returncode:
        raise ValueError(f"{command[0]} operation failed (exit {result.returncode})"
                         + (f"; private log: {log.name}" if log else ""))
    return result.stdout


def docker_inventory():
    ids = run(["docker", "ps", "-aq"]).split()
    return json.loads(run(["docker", "inspect", *ids])) if ids else []


def labels(item):
    return item["Config"].get("Labels") or {}


def environment(item):
    return dict(entry.split("=", 1) for entry in item["Config"]["Env"] if "=" in entry)


def running(item, service):
    return (item["State"]["Running"] and labels(item).get("com.docker.compose.service") == service
            and labels(item).get("com.docker.compose.oneoff", "").lower() != "true")


def host_processes():
    own_namespace = os.readlink("/proc/self/ns/pid")
    for process in sorted(Path("/proc").glob("[0-9]*")):
        try:
            if os.readlink(process / "ns/pid") != own_namespace:
                continue
            arguments = (process / "cmdline").read_bytes().split(b"\0")
            if b"uvicorn" not in arguments or b"app.main:app" not in arguments:
                continue
            cwd = (process / "cwd").resolve(strict=True)
            configuration = dict(entry.split("=", 1) for entry in
                                 (process / "environ").read_bytes().decode(errors="surrogateescape").split("\0")
                                 if "=" in entry)
        except (FileNotFoundError, ProcessLookupError):
            continue
        yield process, cwd, configuration


def listener(process, port):
    sockets = set()
    for path in (process / "fd").iterdir():
        try:
            sockets.add(os.readlink(path))
        except FileNotFoundError:
            pass
    for tcp in ("tcp", "tcp6"):
        for line in (process / "net" / tcp).read_text().splitlines()[1:]:
            fields = line.split()
            if fields[3] == "0A" and int(fields[1].split(":")[1], 16) == port and f"socket:[{fields[9]}]" in sockets:
                return True
    return False


def db_settings(env):
    config = {key: env.get(key) for key in DB_KEYS}
    config["DB_SSLMODE"] = config["DB_SSLMODE"] or "prefer"
    demand(all(config.values()) and env.get("DEPLOYMENT_MODE") == "production",
           "Active Platform has incomplete production database settings")
    demand(config["DB_NAME"] != "road9" and config["DB_SCHEMA"] != "public",
           "Active source must use a dedicated production database/schema")
    return config


def bridge_address(host, platform, containers):
    networks = platform["NetworkSettings"]["Networks"]
    if platform["HostConfig"]["NetworkMode"] == "host":
        return host
    demand(host not in {"127.0.0.1", "localhost", "::1"}, "Container-local source is unreachable from host")
    addresses = set()
    for item in containers:
        if not item["State"]["Running"]:
            continue
        for network, configuration in item["NetworkSettings"]["Networks"].items():
            if network in networks and (host in (configuration.get("Aliases") or [])
                                        or item["Name"] == "/" + host):
                addresses.add(configuration["IPAddress"])
    demand(len(addresses) <= 1, "Source database name resolves to multiple Docker addresses")
    return next(iter(addresses), host)


def console_upstream(console):
    output = run(["docker", "exec", console["Id"], "nginx", "-T"])
    hosts = set(re.findall(r"proxy_pass\s+http://([A-Za-z0-9.-]+):8000(?:/[^\s;]*)?\s*;", output))
    demand(len(hosts) == 1, "Console upstream is missing or ambiguous")
    host = hosts.pop()
    for entry in console["HostConfig"].get("ExtraHosts") or []:
        name, _, address = entry.partition(":")
        if name == host:
            return address
    return host


def compose_plan(container, console):
    metadata = labels(container)
    deployment = Path(metadata["com.docker.compose.project.working_dir"]).resolve(strict=True)
    config_files = metadata["com.docker.compose.project.config_files"].split(",")
    demand(all(Path(path).is_file() for path in config_files), "Effective Compose files are missing")
    private_file(deployment / ".env")
    mounts = {item["Destination"]: item["Source"] for item in container["Mounts"] if item["Type"] == "bind"}
    variables = {"APP_PLATFORM_IMAGE": container["Config"]["Image"], "APP_CONSOLE_IMAGE": console["Config"]["Image"]}
    if "/app" in mounts:
        variables["APP_ROOT"] = mounts["/app"]
    command = ["docker", "compose", "--project-directory", str(deployment), "--env-file", str(deployment / ".env"),
               "-p", metadata["com.docker.compose.project"]]
    for path in config_files:
        command.extend(["-f", path])
    return {"deployment": str(deployment), "compose": command, "variables": variables,
            "container": container["Id"], "image": container["Image"], "config_files": config_files}


def compose_env(site):
    # No incidental environment variables may override the site's private Compose settings.
    return {key: value for key, value in os.environ.items() if key in {"PATH", "HOME", "LANG", "LC_ALL"}} | site["variables"]


def compose_service(site, override=None):
    command = site["compose"] + (["-f", str(override)] if override else [])
    config = json.loads(run(command + ["config", "--format", "json"], env=compose_env(site)))
    return config["services"]["platform"]


def verify_compose(site, active):
    # Compose labels represent the effective files. Check the inputs that affect runtime
    # and data bindings against the live container before using them for recreation.
    config = compose_service(site)
    stored_hash = labels(active).get("com.docker.compose.config-hash")
    if stored_hash:
        hashes = run(site["compose"] + ["config", "--hash", "platform"], env=compose_env(site)).split()
        demand(hashes == ["platform", stored_hash], "Compose config hash differs from the running Platform")
    current = environment(active)
    demand(all(current.get(key) == str(value) for key, value in config.get("environment", {}).items()),
           "Resolved Compose Platform environment differs from the active container")
    image = run(["docker", "image", "inspect", "--format", "{{.Id}}", config["image"]]).strip()
    demand(image == active["Image"], "Resolved Compose image differs from the active container")
    live_binds = {(item["Source"], item["Destination"], not item["RW"])
                  for item in active["Mounts"] if item["Type"] == "bind"}
    binds = {(item["source"], item["target"], bool(item.get("read_only")))
             for item in config.get("volumes", []) if item["type"] == "bind"}
    demand(binds == live_binds, "Compose bind mounts differ from effective Platform mounts")


def discover():
    containers = docker_inventory()
    consoles = [item for item in containers if running(item, "console2")]
    dockers = [item for item in containers if running(item, "platform")]
    native = [(process, cwd, env) for process, cwd, env in host_processes() if listener(process, 8000)]
    demand(len(consoles) == 1, f"Expected one running Console; found {len(consoles)}")
    demand(len(dockers) + len(native) == 1,
           f"Expected one Platform; running Docker IDs={[item['Id'][:12] for item in dockers]}, "
           f"native PIDs={[p.name for p, _, _ in native]}")
    console = consoles[0]
    upstream = console_upstream(console)
    if dockers:
        active = dockers[0]
        networks = active["NetworkSettings"]["Networks"]
        console_networks = console["NetworkSettings"]["Networks"]
        matches = any(network in console_networks and
                      (upstream in (entry.get("Aliases") or []) or upstream == entry["IPAddress"])
                      for network, entry in networks.items())
        demand(matches, "Console upstream does not match the running Docker Platform")
        site = compose_plan(active, console)
        verify_compose(site, active)
        env = environment(active)
        source = db_settings(env)
        address = bridge_address(source["DB_HOST"], active, containers)
        site.update(kind="compose", project=labels(active)["com.docker.compose.project"])
    else:
        process, cwd, env = native[0]
        root = cwd.parents[1]
        demand(cwd == root / "app/platform" and Path("/app").resolve() == root / "app",
               "Live native Platform cwd and /app point to different releases")
        kind = "traffic" if (root / "traffic").is_file() else "host-platform"
        state = json.loads(private_file(root / "state/site.json").read_text())
        demand((root / kind).is_file() and upstream == state["bind_address"],
               "Native launcher or Console upstream differs from the live Platform")
        source = db_settings(env)
        state_source = db_settings(state["environment"])
        # traffic refreshes a bundled database's address without trusting the stopped container's env.
        if state.get("database_service"):
            state_source["DB_HOST"] = source["DB_HOST"]
        demand(state_source == source, "Native launcher database configuration differs from the live Platform")
        site = {"kind": kind, "root": str(root), "deployment": state["deployment_root"],
                "project": state["project"], "listener_pid": int(process.name), "bind": state["bind_address"]}
        address = source["DB_HOST"]
    demand(labels(console).get("com.docker.compose.project") == site["project"],
           "Console and Platform belong to different deployments")
    return site | {"console": console["Id"], "upstream": upstream, "source": source,
                   "source_address": address, "runtime_profile": env.get("APP_RUNTIME_PROFILE", "live")}
