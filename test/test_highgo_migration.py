"""Regression tests for the production HighGo tool's lifecycle and recovery gates."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "deploy/highgo-migration"), str(ROOT / "deploy/native-platform")]
import cutover  # noqa: E402
import hg_probe  # noqa: E402
import site_discovery  # noqa: E402


class ProbeError(Exception):
    sqlstate = None


class CutoverTests(unittest.TestCase):
    def test_classifies_connection_failure(self):
        for message, status in (
            ("connection refused", "HG_NETWORK"), ("authentication failed", "HG_AUTH"),
            ('database "test" does not exist', "HG_DATABASE"), ("certificate verify failed", "HG_TLS"),
        ):
            with self.subTest(message=message):
                self.assertEqual(hg_probe.failure_code(ProbeError(message)), status)

    def test_backend_preflight_uses_registered_stage_for_each_launcher(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(cutover, "run") as runner, \
                patch.object(cutover, "native_candidate", return_value={"environment": {}}), \
                patch.object(cutover, "compose_override", return_value=Path(directory) / "override.json"), \
                patch.object(cutover, "verify_compose"), patch.object(cutover, "docker_inventory") as inventory:
            workspace = Path(directory)
            inventory.return_value = [{"Image": "image", "Id": "cid", "Config": {"Labels": {
                "com.docker.compose.project": "prod", "com.docker.compose.service": "platform"
            }}}]
            for kind in ("traffic", "host-platform", "compose"):
                site = {"kind": kind, "root": directory, "project": "prod", "container": "cid", "image": "image",
                        "compose": ["docker", "compose"], "variables": {}}
                cutover.up_platform(site, workspace, {}, {}, launch=False)
                command = runner.call_args.args[0]
                self.assertIn("preflight", command)
                self.assertNotIn("highgo-preflight", command)
                if kind == "compose":
                    self.assertIn("--no-deps", command)

    def test_restart_source_refused_after_launch_intent(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(cutover, "read_json",
                return_value={"stage": "launching-highgo"}), patch.object(cutover, "run") as runner:
            with self.assertRaisesRegex(ValueError, "only before"):
                cutover.operate(Path(directory), Mock(command="restore-source"))
            runner.assert_not_called()

    def test_ambiguous_live_native_and_docker_are_refused(self):
        def item(service):
            return {"Id": service, "State": {"Running": True}, "Config": {"Labels": {
                "com.docker.compose.service": service,
            }}}

        with patch.object(site_discovery, "docker_inventory", return_value=[item("console2"), item("platform")]), \
             patch.object(site_discovery, "host_processes", return_value=[(Path("/proc/42"), Path("/pkg"), {})]), \
             patch.object(site_discovery, "listener", return_value=True):
            with self.assertRaisesRegex(ValueError, "native PIDs"):
                site_discovery.discover()

    def test_override_only_changes_platform_connection(self):
        base = {"image": "platform-image", "environment": {"KAFKA_BOOTSTRAP": "kafka", "DB_PASSWORD": "source"}}
        target = {"DB_PASSWORD": 'literal$with${special} " \\ chars'}
        merged = base | {"environment": base["environment"] | target}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(cutover, "compose_service", side_effect=[base, merged]):
            result = cutover.compose_override({}, Path(directory), target)
            output = json.loads(result.read_text())
            self.assertEqual(output["services"]["platform"]["environment"]["DB_PASSWORD"],
                             target["DB_PASSWORD"].replace("$", "$$"))


if __name__ == "__main__":
    unittest.main()
