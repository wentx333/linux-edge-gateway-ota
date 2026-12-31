import importlib.util
import io
import json
import os
import subprocess
from contextlib import redirect_stderr
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "hawkbit.py"
COMPOSE_PATH = Path(__file__).resolve().parents[1] / "compose.yaml"
PROVISION_PATH = (
    Path(__file__).resolve().parents[1]
    / "meta-remote-ota/recipes-support/remote-ota-provision/files/remote-ota-provision"
)
UPDATER_APPEND_PATH = (
    Path(__file__).resolve().parents[1]
    / "meta-remote-ota/recipes-support/rauc-hawkbit-updater/rauc-hawkbit-updater_%.bbappend"
)
UPDATER_DROPIN_PATH = (
    Path(__file__).resolve().parents[1]
    / "meta-remote-ota/recipes-support/rauc-hawkbit-updater/files/rauc-hawkbit-updater.service.d/10-persistent-config.conf"
)
BOOT_COMPLETE_RECIPE_PATH = (
    Path(__file__).resolve().parents[1]
    / "meta-remote-ota/recipes-core/remote-ota-boot-complete/remote-ota-boot-complete.bb"
)
BOOT_COMPLETE_DROPIN_PATH = (
    Path(__file__).resolve().parents[1]
    / "meta-remote-ota/recipes-core/remote-ota-boot-complete/files/boot-complete.target.d/10-remote-ota.conf"
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_FIXTURE_DIR = PROJECT_ROOT / "tests/fixtures/meta-rauc-qemux86"
RAUC_QEMU_WKS_PATH = (
    PROJECT_ROOT
    / "layers/meta-rauc-community/meta-rauc-qemux86/wic/qemux86-grub-efi.wks"
)
RAUC_QEMU_SYSTEM_CONF_PATH = (
    PROJECT_ROOT
    / "layers/meta-rauc-community/meta-rauc-qemux86/recipes-core/rauc/files/qemux86-64/system.conf"
)
SPEC = importlib.util.spec_from_file_location("hawkbit", MODULE_PATH)
hawkbit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hawkbit)


class HawkbitHelperTests(unittest.TestCase):
    def test_hawkbit_http_port_defaults_to_loopback_only(self):
        compose = COMPOSE_PATH.read_text(encoding="utf-8")
        self.assertIn('127.0.0.1:${HAWKBIT_PORT:-8080}:8080', compose)

    def test_accepts_http_and_https_urls(self):
        hawkbit.HawkbitApi("http://localhost:8080", "admin", "secret")
        hawkbit.HawkbitApi("https://ota.example.com", "admin", "secret")

    def test_rejects_invalid_url_scheme(self):
        with self.assertRaises(hawkbit.ApiError):
            hawkbit.HawkbitApi("ftp://ota.example.com", "admin", "secret")

    def test_validates_target_id_characters(self):
        hawkbit.validate_target_id("gateway-001_A.2")
        with self.assertRaises(hawkbit.ApiError):
            hawkbit.validate_target_id("gateway/001")

    def test_token_file_is_private_and_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token.txt"
            hawkbit.save_token(path, "a" * 32)
            self.assertEqual(path.read_text(encoding="ascii"), "a" * 32 + "\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                hawkbit.save_token(path, "b" * 32)

    def test_existing_token_file_blocks_target_creation_before_api_call(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "existing-token.txt"
            path.write_text("a" * 32 + "\n", encoding="ascii")
            with patch.object(hawkbit, "read_admin_password", return_value="secret"), \
                 patch.object(hawkbit, "HawkbitApi") as api_class:
                errors = io.StringIO()
                with redirect_stderr(errors):
                    result = hawkbit.main([
                        "create-target", "--id", "gateway-001", "--token-file", str(path)
                    ])
            self.assertEqual(result, 1)
            api_class.return_value.create_target.assert_not_called()
            self.assertIn("already exists", errors.getvalue())

    def test_upload_artifact_streams_multipart_content(self):
        received = {}

        class UploadHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                received["path"] = self.path
                received["content_type"] = self.headers.get("Content-Type", "")
                content_length = int(self.headers["Content-Length"])
                body = bytearray()
                while len(body) < content_length:
                    body.extend(self.rfile.read(min(65536, content_length - len(body))))
                received["body"] = bytes(body)
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"uploaded": True}).encode("ascii"))

            def log_message(self, _format, *_args):
                return

        server = HTTPServer(("127.0.0.1", 0), UploadHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                bundle = Path(directory) / "demo.raucb"
                bundle.write_bytes(b"sample-update-bundle" * 1024)
                api = hawkbit.HawkbitApi(
                    f"http://127.0.0.1:{server.server_port}", "admin", "secret"
                )
                with patch.object(Path, "read_bytes", side_effect=AssertionError("must stream")):
                    result = api.upload_artifact(42, bundle)
            self.assertEqual(result, {"uploaded": True})
            self.assertEqual(received["path"], "/rest/v1/softwaremodules/42/artifacts")
            self.assertIn("multipart/form-data", received["content_type"])
            self.assertIn(b"name=\"file\"; filename=\"demo.raucb\"", received["body"])
            self.assertIn(b"sample-update-bundle", received["body"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_create_target_checks_existing_id_then_posts_target_credentials(self):
        requests = []

        class ManagementHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(("GET", self.path, self.headers.get("Authorization")))
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self):
                content_length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(content_length)
                requests.append(("POST", self.path, self.headers.get("Authorization"), body))
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps([{"id": "gateway-410-001"}]).encode("ascii"))

            def log_message(self, _format, *_args):
                return

        server = HTTPServer(("127.0.0.1", 0), ManagementHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            api = hawkbit.HawkbitApi(
                f"http://127.0.0.1:{server.server_port}", "admin", "secret"
            )
            result = api.create_target("gateway-410-001", "a" * 32)
            self.assertEqual(result, [{"id": "gateway-410-001"}])
            self.assertEqual(requests[0][0:2], ("GET", "/rest/v1/targets/gateway-410-001"))
            self.assertEqual(requests[1][0:2], ("POST", "/rest/v1/targets"))
            self.assertTrue(requests[0][2].startswith("Basic "))
            self.assertTrue(requests[1][2].startswith("Basic "))
            self.assertEqual(json.loads(requests[1][3]), [{
                "controllerId": "gateway-410-001",
                "name": "gateway-410-001",
                "securityToken": "a" * 32,
            }])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_publish_bundle_creates_module_uploads_and_assigns_release(self):
        requests = []

        class ManagementHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                content_length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(content_length)
                requests.append((self.path, self.headers.get("Content-Type", ""), body))
                if self.path == "/rest/v1/softwaremodules":
                    response = [{"id": 17}]
                elif self.path == "/rest/v1/softwaremodules/17/artifacts":
                    response = {"id": 31}
                elif self.path == "/rest/v1/distributionsets":
                    response = [{"id": 42}]
                elif self.path == "/rest/v1/distributionsets/42/assignedTargets":
                    response = {"assignedActions": [{"id": "action-7"}]}
                else:
                    self.send_error(404)
                    return
                payload = json.dumps(response).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, _format, *_args):
                return

        server = HTTPServer(("127.0.0.1", 0), ManagementHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                bundle = Path(directory) / "demo-1.0.1.raucb"
                bundle.write_bytes(b"signed-demo-bundle")
                api = hawkbit.HawkbitApi(
                    f"http://127.0.0.1:{server.server_port}", "admin", "secret"
                )
                result = api.publish_bundle("gateway-410-001", bundle, "1.0.1")

            self.assertEqual(result, (17, 42, "action-7"))
            self.assertEqual([call[0] for call in requests], [
                "/rest/v1/softwaremodules",
                "/rest/v1/softwaremodules/17/artifacts",
                "/rest/v1/distributionsets",
                "/rest/v1/distributionsets/42/assignedTargets",
            ])
            module = json.loads(requests[0][2])
            self.assertEqual(module[0]["version"], "1.0.1")
            self.assertIn("multipart/form-data", requests[1][1])
            self.assertIn(b"signed-demo-bundle", requests[1][2])
            distribution = json.loads(requests[2][2])
            self.assertEqual(distribution[0]["modules"], [{"id": 17}])
            self.assertEqual(json.loads(requests[3][2]), [{"id": "gateway-410-001"}])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class RemoteProvisionTests(unittest.TestCase):
    def test_boot_complete_extends_systemd_unit_without_file_collision(self):
        recipe = BOOT_COMPLETE_RECIPE_PATH.read_text(encoding="utf-8")
        dropin = BOOT_COMPLETE_DROPIN_PATH.read_text(encoding="utf-8")

        self.assertIn('file://boot-complete.target.d/10-remote-ota.conf', recipe)
        self.assertIn("${systemd_system_unitdir}/boot-complete.target.d/10-remote-ota.conf", recipe)
        self.assertNotIn('SYSTEMD_SERVICE:${PN} = "boot-complete.target"', recipe)
        self.assertIn("Wants=network-online.target", dropin)
        self.assertIn("After=network-online.target", dropin)

    def test_updater_configuration_is_on_persistent_data_partition(self):
        append = UPDATER_APPEND_PATH.read_text(encoding="utf-8")
        dropin = UPDATER_DROPIN_PATH.read_text(encoding="utf-8")
        wks_path = RAUC_QEMU_WKS_PATH
        if not wks_path.is_file():
            wks_path = UPSTREAM_FIXTURE_DIR / "qemux86-grub-efi.wks"
        system_conf_path = RAUC_QEMU_SYSTEM_CONF_PATH
        if not system_conf_path.is_file():
            system_conf_path = UPSTREAM_FIXTURE_DIR / "system.conf"
        wks = wks_path.read_text(encoding="utf-8")
        rauc_system = system_conf_path.read_text(encoding="utf-8")

        self.assertIn('SYSTEMD_AUTO_ENABLE:${PN} = "enable"', append)
        self.assertIn("ln -s /data/${PN}/config.conf", append)
        self.assertIn("RequiresMountsFor=/data/rauc-hawkbit-updater/config.conf", dropin)
        self.assertIn("ConditionPathExists=/data/rauc-hawkbit-updater/config.conf", dropin)
        self.assertIn("--label data", wks)
        self.assertIn("part /data", wks)
        self.assertIn("data-directory=/data/", rauc_system)

    def test_secure_provisioning_writes_private_config_and_enables_updater(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "data" / "rauc-hawkbit-updater"
            mounts_file = root / "mounts"
            mounts_file.write_text("/dev/test /data ext4 rw 0 0\n", encoding="ascii")
            provision_script = root / "remote-ota-provision"
            script_text = PROVISION_PATH.read_text(encoding="utf-8")
            script_text = script_text.replace(
                "CONFIG_DIR=/data/rauc-hawkbit-updater", f"CONFIG_DIR={config_dir}"
            ).replace(
                "PROC_MOUNTS=/proc/mounts", f"PROC_MOUNTS={mounts_file}"
            )
            provision_script.write_text(script_text, encoding="utf-8")
            provision_script.chmod(0o755)

            fake_bin = root / "bin"
            fake_bin.mkdir()
            commands = {
                "id": "#!/bin/sh\necho 0\n",
                "chown": "#!/bin/sh\nexit 0\n",
                "systemctl": "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$SYSTEMCTL_LOG\"\n",
            }
            for name, body in commands.items():
                command_path = fake_bin / name
                command_path.write_text(body, encoding="utf-8")
                command_path.chmod(0o755)

            token_file = root / "target-token.txt"
            token_file.write_text("0123456789abcdef" * 2 + "\n", encoding="ascii")
            systemctl_log = root / "systemctl.log"
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
            environment["SYSTEMCTL_LOG"] = str(systemctl_log)
            common_args = [
                str(provision_script),
                "--server", "ota.example.com:443",
                "--target", "gateway-410-001",
                "--token-file", str(token_file),
                "--product", "Factory Edge Gateway",
                "--model", "GW-410",
                "--hw-revision", "pcb-r2",
                "--channel", "stable",
            ]

            secure = subprocess.run(common_args, capture_output=True, text=True, env=environment)
            self.assertEqual(secure.returncode, 0, secure.stderr)
            config_file = config_dir / "config.conf"
            config = config_file.read_text(encoding="utf-8")
            self.assertIn("ssl = true", config)
            self.assertIn("ssl_verify = true", config)
            self.assertIn("model = GW-410", config)
            self.assertIn("hw_revision = pcb-r2", config)
            self.assertIn("update_channel = stable", config)
            self.assertIn("auth_token = " + "0123456789abcdef" * 2, config)
            self.assertEqual(config_file.stat().st_mode & 0o777, 0o640)
            self.assertEqual(config_dir.stat().st_mode & 0o777, 0o750)
            self.assertIn("enable --now rauc-hawkbit-updater.service", systemctl_log.read_text())

            insecure = subprocess.run(common_args + ["--insecure-demo"], capture_output=True, text=True, env=environment)
            self.assertEqual(insecure.returncode, 0, insecure.stderr)
            self.assertIn("ssl = false", config_file.read_text(encoding="utf-8"))
            self.assertIn("WARNING", insecure.stderr)

            invalid = subprocess.run(
                common_args + ["--model", "GW-410\nmalicious"],
                capture_output=True, text=True, env=environment,
            )
            self.assertEqual(invalid.returncode, 2)

    def test_provisioning_refuses_to_write_if_data_partition_is_unmounted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            provision_script = root / "remote-ota-provision"
            mounts_file = root / "mounts"
            mounts_file.write_text("/dev/root / ext4 rw 0 0\n", encoding="ascii")
            script_text = PROVISION_PATH.read_text(encoding="utf-8").replace(
                "PROC_MOUNTS=/proc/mounts", f"PROC_MOUNTS={mounts_file}"
            )
            provision_script.write_text(script_text, encoding="utf-8")
            provision_script.chmod(0o755)

            fake_bin = root / "bin"
            fake_bin.mkdir()
            fake_id = fake_bin / "id"
            fake_id.write_text("#!/bin/sh\necho 0\n", encoding="ascii")
            fake_id.chmod(0o755)
            token_file = root / "token.txt"
            token_file.write_text("0123456789abcdef" * 2 + "\n", encoding="ascii")
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}:{environment['PATH']}"

            result = subprocess.run(
                [
                    str(provision_script),
                    "--server", "ota.example.com:443",
                    "--target", "gateway-410-001",
                    "--token-file", str(token_file),
                ],
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertEqual(result.returncode, 1)
            self.assertIn("Persistent /data partition is not mounted", result.stderr)


if __name__ == "__main__":
    unittest.main()
