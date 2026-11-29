import hashlib
import hmac
import base64
import json
import os
import re
import secrets
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import UUID

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


ROOT = Path(os.getenv("SNAPSHOT_DIR", "/snapshots"))
SECRET = os.getenv("POSTGRES_APP_ROLE_SECRET") or os.getenv("POSTGRES_PASSWORD", "")
TOKEN = hmac.new(SECRET.encode(), b"qurate-snapshot-worker", hashlib.sha256).hexdigest()
KEY_TEXT = os.getenv("SNAPSHOT_ENCRYPTION_KEY", "")
KEY = base64.urlsafe_b64decode(KEY_TEXT + "=" * (-len(KEY_TEXT) % 4)) if KEY_TEXT else b""
DB_RE = re.compile(r"^u_[a-z0-9_]{1,61}$")
MAGIC = b"QSNAP1"


def encrypt_file(source: Path, destination: Path, dbname: str, version_id: str) -> tuple[str, int]:
    nonce = secrets.token_bytes(12)
    aad = f"qurate-snapshot-v1:{dbname}:{version_id}".encode()
    encryptor = Cipher(algorithms.AES(KEY), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(aad)
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as input_file, destination.open("xb") as output_file:
        header = MAGIC + nonce
        output_file.write(header)
        digest.update(header)
        size += len(header)
        while chunk := input_file.read(1024 * 1024):
            encrypted = encryptor.update(chunk)
            output_file.write(encrypted)
            digest.update(encrypted)
            size += len(encrypted)
        tail = encryptor.finalize()
        output_file.write(tail + encryptor.tag)
        digest.update(tail + encryptor.tag)
        size += len(tail) + len(encryptor.tag)
        output_file.flush()
        os.fsync(output_file.fileno())
    return digest.hexdigest(), size


class Handler(BaseHTTPRequestHandler):
    server_version = "QurateSnapshot/1"

    def log_message(self, _format, *_args):
        return

    def send_json(self, status: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("X-Snapshot-Token", ""), TOKEN):
            self.send_json(403, {"error": "forbidden"})
            return
        if self.path == "/snapshot/delete":
            self.delete_snapshot()
            return
        if self.path != "/snapshot":
            self.send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 2048:
                raise ValueError("invalid request size")
            payload = json.loads(self.rfile.read(length))
            dbname = str(payload.get("dbname", ""))
            version_id = str(UUID(str(payload.get("version_id", ""))))
            if not DB_RE.fullmatch(dbname):
                raise ValueError("invalid database name")
            self.create_snapshot(dbname, version_id)
        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_json(400, {"error": "invalid snapshot request"})

    def create_snapshot(self, dbname: str, version_id: str):
        directory = ROOT / dbname
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.chmod(0o700)
        destination = directory / f"{version_id}.dump.enc"
        descriptor, temporary_name = tempfile.mkstemp(prefix="qurate-dump-", dir=directory)
        os.close(descriptor)
        raw_dump = Path(temporary_name)
        encrypted_tmp = directory / f".{version_id}.tmp"
        try:
            env = os.environ.copy()
            env.update({
                "PGHOST": os.getenv("POSTGRES_HOST", "postgres"),
                "PGPORT": os.getenv("POSTGRES_PORT", "5432"),
                "PGUSER": os.getenv("POSTGRES_USER", "postgres"),
                "PGPASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
                "PGSSLMODE": os.getenv("PGSSLMODE", "prefer"),
            })
            subprocess.run(
                ["pg_dump", "--format=custom", "--compress=6", "--no-owner", "--no-acl", "--file", str(raw_dump), dbname],
                env=env, check=True, timeout=int(os.getenv("SNAPSHOT_TIMEOUT_SECONDS", "300")),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            checksum, size = encrypt_file(raw_dump, encrypted_tmp, dbname, version_id)
            encrypted_tmp.chmod(0o600)
            os.replace(encrypted_tmp, destination)
            self.send_json(201, {
                "path": f"{dbname}/{version_id}.dump.enc",
                "sha256": checksum,
                "bytes": size,
            })
        except Exception:
            encrypted_tmp.unlink(missing_ok=True)
            self.send_json(503, {"error": "snapshot creation failed"})
        finally:
            raw_dump.unlink(missing_ok=True)

    def delete_snapshot(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 2048:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            dbname = str(payload.get("dbname", ""))
            version_id = str(UUID(str(payload.get("version_id", ""))))
            if not DB_RE.fullmatch(dbname):
                raise ValueError
            (ROOT / dbname / f"{version_id}.dump.enc").unlink(missing_ok=True)
            self.send_json(200, {"deleted": True})
        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_json(400, {"error": "invalid snapshot request"})


if not SECRET:
    raise RuntimeError("POSTGRES_APP_ROLE_SECRET or POSTGRES_PASSWORD is required")
if len(KEY) != 32:
    raise RuntimeError("SNAPSHOT_ENCRYPTION_KEY must decode to 32 bytes")
ROOT.mkdir(parents=True, exist_ok=True)
HTTPServer(("0.0.0.0", int(os.getenv("SNAPSHOT_PORT", "8765"))), Handler).serve_forever()
