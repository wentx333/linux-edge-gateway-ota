#!/usr/bin/env python3
"""Small standard-library helper for the hawkBit Management API."""

from __future__ import annotations

import argparse
import base64
import getpass
import http.client
import json
import os
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class ApiError(RuntimeError):
    pass


def read_admin_password() -> str:
    password = os.environ.get("HAWKBIT_ADMIN_PASSWORD")
    if password:
        return password
    return getpass.getpass("hawkBit administrator password: ")


class HawkbitApi:
    def __init__(self, base_url: str, username: str, password: str):
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ApiError("服务地址应包含 http:// 或 https://，例如 http://localhost:8080")
        self.base_url = base_url.rstrip("/")
        credential = base64.b64encode(f"{username}:{password}".encode()).decode()
        self.auth_header = f"Basic {credential}"

    def request(self, method: str, path: str, *, json_body=None, raw_body=None, content_type=None):
        if json_body is not None and raw_body is not None:
            raise ApiError("一次请求不能同时使用 JSON 与原始请求体")
        url = f"{self.base_url}/rest/v1/{path.lstrip('/')}"
        headers = {"Authorization": self.auth_header, "Accept": "application/json"}
        body = None
        if json_body is not None:
            body = json.dumps(json_body, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json;charset=UTF-8"
        elif raw_body is not None:
            body = raw_body
            headers["Content-Type"] = content_type or "application/octet-stream"
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
                if not payload:
                    return None
                try:
                    return json.loads(payload)
                except json.JSONDecodeError:
                    return payload
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ApiError(f"hawkBit API 返回 HTTP {exc.code} {method} {path}\n{detail}") from exc
        except urllib.error.URLError as exc:
            raise ApiError(f"无法连接 hawkBit {self.base_url}: {exc.reason}") from exc

    def create_target(self, target_id: str, token: str):
        encoded = urllib.parse.quote(target_id, safe="")
        try:
            existing = self.request("GET", f"targets/{encoded}")
        except ApiError as exc:
            if "HTTP 404" not in str(exc):
                raise
            existing = None
        if existing:
            raise ApiError(f"目标 {target_id!r} 已存在。请使用新 ID，避免覆盖现有设备配置")
        result = self.request("POST", "targets", json_body=[{
            "controllerId": target_id,
            "name": target_id,
            "securityToken": token,
        }])
        return result

    def configure_demo_polling(self):
        # Faster polling is useful only for an isolated demonstration.
        for key, value in (("pollingTime", "00:00:30"), ("pollingOverdueTime", "00:03:00")):
            self.request("PUT", f"system/configs/{key}", json_body={"value": value})

    def publish_bundle(self, target_id: str, bundle_path: Path, version: str):
        if not bundle_path.is_file() or bundle_path.suffix != ".raucb":
            raise ApiError("请提供已签名的 .raucb 更新包")
        if not version or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-" for ch in version):
            raise ApiError("版本号只能使用字母、数字、点、下划线、加号和连字符")

        module_name = f"{target_id}-{version}"
        module_result = self.request("POST", "softwaremodules", json_body=[{
            "name": module_name,
            "version": version,
            "type": "os",
        }])
        module_id = module_result[0]["id"]
        self.upload_artifact(module_id, bundle_path)

        distribution_name = f"{module_name}-distribution"
        distribution_result = self.request("POST", "distributionsets", json_body=[{
            "name": distribution_name,
            "description": f"RAUC signed update for {target_id}",
            "version": version,
            "modules": [{"id": module_id}],
            "type": "os",
        }])
        distribution_id = distribution_result[0]["id"]

        assign_result = self.request(
            "POST",
            f"distributionsets/{distribution_id}/assignedTargets",
            json_body=[{"id": target_id}],
        )
        actions = assign_result.get("assignedActions") or []
        if not actions or not actions[-1].get("id"):
            raise ApiError(
                "hawkBit 已收到分发指令，但没有返回 action ID。请在管理界面检查该目标的更新状态"
            )
        action_id = actions[-1]["id"]
        return module_id, distribution_id, action_id

    def upload_artifact(self, module_id, bundle_path: Path):
        """Upload a bundle in bounded chunks instead of loading it into RAM."""
        parsed = urllib.parse.urlparse(self.base_url)
        boundary = f"----ota-{secrets.token_hex(16)}"
        filename = bundle_path.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
        prefix = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8")
        suffix = f"\r\n--{boundary}--\r\n".encode("ascii")
        endpoint = f"softwaremodules/{urllib.parse.quote(str(module_id), safe='')}/artifacts"
        path = f"{parsed.path.rstrip('/')}/rest/v1/{endpoint}"
        if parsed.scheme == "https":
            connection = http.client.HTTPSConnection(
                parsed.hostname, parsed.port, timeout=60, context=ssl.create_default_context()
            )
        else:
            connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=60)

        headers = {
            "Authorization": self.auth_header,
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(prefix) + bundle_path.stat().st_size + len(suffix)),
            "Connection": "close",
        }
        try:
            connection.putrequest("POST", path)
            for name, value in headers.items():
                connection.putheader(name, value)
            connection.endheaders()
            connection.send(prefix)
            with bundle_path.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    connection.send(chunk)
            connection.send(suffix)
            response = connection.getresponse()
            payload = response.read()
            if not 200 <= response.status < 300:
                detail = payload.decode("utf-8", errors="replace")
                raise ApiError(
                    f"hawkBit API 返回 HTTP {response.status} POST {endpoint}\n{detail}"
                )
            if not payload:
                return None
            try:
                return json.loads(payload)
            except json.JSONDecodeError:
                return payload
        except (http.client.HTTPException, OSError) as exc:
            raise ApiError(f"上传更新包到 hawkBit 失败: {exc}") from exc
        finally:
            connection.close()

    def action_status(self, target_id: str, action_id: str):
        path = (
            f"targets/{urllib.parse.quote(target_id, safe='')}/actions/"
            f"{urllib.parse.quote(action_id, safe='')}/status?offset=0&limit=20&sort=id:DESC"
        )
        return self.request("GET", path)


def save_token(path: Path, token: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as output:
        output.write(token + "\n")


def validate_target_id(target_id: str):
    if not target_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in target_id):
        raise ApiError("目标 ID 只能使用字母、数字、点、下划线或连字符")


def build_parser():
    parser = argparse.ArgumentParser(description="Provision a hawkBit target and publish RAUC bundles")
    parser.add_argument("--url", default="http://localhost:8080", help="hawkBit management URL")
    parser.add_argument("--user", default=os.environ.get("HAWKBIT_ADMIN_USER", "admin"))
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create-target", help="Create one hawkBit target with a random token")
    create.add_argument("--id", required=True, help="Stable device ID, for example qemu-gateway-001")
    create.add_argument("--token-file", type=Path, help="Private token path, defaults to build/<ID>-token.txt")
    create.add_argument(
        "--demo-polling",
        action="store_true",
        help="Set server-wide 30-second polling intervals for an isolated lab",
    )

    publish = subparsers.add_parser("publish", help="Upload a signed RAUC bundle and assign it to a target")
    publish.add_argument("--target", required=True)
    publish.add_argument("--version", required=True)
    publish.add_argument("--bundle", type=Path, required=True)

    status = subparsers.add_parser("status", help="Read update action status from hawkBit")
    status.add_argument("--target", required=True)
    status.add_argument("--action", required=True)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        password = read_admin_password()
        api = HawkbitApi(args.url, args.user, password)
        if args.command == "create-target":
            validate_target_id(args.id)
            token_file = args.token_file or Path("build") / f"{args.id}-token.txt"
            if token_file.exists():
                raise ApiError(f"Token file already exists at {token_file}. Choose a new target ID or path")
            token = secrets.token_hex(16)
            if args.demo_polling:
                api.configure_demo_polling()
            api.create_target(args.id, token)
            save_token(token_file, token)
            print(f"Created target {args.id!r}. Private token saved to {token_file}")
            print("Configure the QEMU target with the saved token file and the server address 10.0.2.2:8080.")
            print("The token file is mode 0600 and is excluded from the project archive.")
        elif args.command == "publish":
            module_id, distribution_id, action_id = api.publish_bundle(
                args.target, args.bundle, args.version
            )
            print(f"Uploaded module {module_id}; created distribution {distribution_id}.")
            print(f"Assigned update action {action_id} to target {args.target}.")
        elif args.command == "status":
            result = api.action_status(args.target, args.action)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ApiError, OSError, KeyError, IndexError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
