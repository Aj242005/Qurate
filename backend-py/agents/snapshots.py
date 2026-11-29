import hashlib
import hmac
import os

import requests


class SnapshotStore:
    def __init__(self, secret: str):
        self.enabled = os.getenv("SNAPSHOTS_ENABLED", "true").strip().lower() not in {"0", "false", "no"}
        host = os.getenv("SNAPSHOT_WORKER_HOST")
        self.base_url = (
            f"http://{host}" if host else os.getenv("SNAPSHOT_WORKER_URL", "http://postgres-snapshots:8765")
        ).rstrip("/")
        self.token = hmac.new(secret.encode(), b"qurate-snapshot-worker", hashlib.sha256).hexdigest()

    def create(self, dbname: str, version_id: str) -> dict:
        if not self.enabled:
            raise RuntimeError("Database changes are disabled because durable snapshots are unavailable")
        response = requests.post(
            f"{self.base_url}/snapshot",
            json={"dbname": dbname, "version_id": version_id},
            headers={"X-Snapshot-Token": self.token},
            timeout=(5, 330),
        )
        response.raise_for_status()
        return response.json()

    def delete(self, dbname: str, version_id: str) -> None:
        response = requests.post(
            f"{self.base_url}/snapshot/delete",
            json={"dbname": dbname, "version_id": version_id},
            headers={"X-Snapshot-Token": self.token},
            timeout=(5, 15),
        )
        response.raise_for_status()
