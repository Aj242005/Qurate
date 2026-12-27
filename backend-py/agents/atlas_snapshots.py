"""Encrypted pg_dump snapshots for serverless workers, using the QSNAP1 format."""
import base64
import hashlib
import os
import re
import secrets
import subprocess
from importlib.metadata import distribution
from tempfile import TemporaryFile
from uuid import UUID

import gridfs
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from pymongo.write_concern import WriteConcern


class AtlasSnapshots:
    def __init__(self, database):
        self.fs = gridfs.GridFSBucket(database, bucket_name="workspace_snapshots",
                                    write_concern=WriteConcern(w="majority"))
        self.key = base64.urlsafe_b64decode(os.environ["SNAPSHOT_ENCRYPTION_KEY"] + "==")
        if len(self.key) != 32:
            raise RuntimeError("Invalid snapshot key")

    @staticmethod
    def path(dbname, version_id):
        if not re.fullmatch(r"u_[a-z0-9_]{1,61}", dbname):
            raise ValueError("Invalid workspace name")
        return f"{dbname}/{UUID(str(version_id))}.dump.enc"

    def create(self, dbname, version_id):
        path = self.path(dbname, version_id)
        binary = distribution("pgserver-pg18").locate_file("pgserver/pginstall/bin/pg_dump")
        # pgserver's Linux libpq lacks SSL. Use the TLS-enabled PostgreSQL 18
        # client library already bundled with psycopg, only for this child.
        libdir = distribution("psycopg-binary").locate_file("psycopg_binary.libs")
        tls_client = next(libdir.glob("libpq-*.so.5*"))
        env = {
            "LD_PRELOAD": str(tls_client),
            "PGHOST": os.getenv("PGHOST_UNPOOLED") or os.environ["POSTGRES_HOST"],
            "PGPORT": os.getenv("POSTGRES_PORT", "5432"),
            "PGUSER": os.environ["POSTGRES_USER"],
            "PGPASSWORD": os.environ["POSTGRES_PASSWORD"],
            "PGSSLMODE": os.getenv("PGSSLMODE", "require"),
            "PGCONNECT_TIMEOUT": "12",
        }
        # TemporaryFile is private and unlinked on Linux. Upload only complete,
        # authenticated ciphertext and wait for majority acknowledgement.
        with TemporaryFile() as dump:
            subprocess.run([str(binary), "--format=custom", "--no-owner", "--no-acl",
                            "--lock-wait-timeout=10s", dbname], check=True, timeout=120,
                           env=env, stdout=dump, stderr=subprocess.DEVNULL)
            if dump.tell() < 5 or dump.tell() > 96 * 1024 * 1024:
                raise RuntimeError("Snapshot outside serverless size bounds")
            dump.seek(0)
            if dump.read(5) != b"PGDMP":
                raise RuntimeError("Invalid snapshot")
            dump.seek(0)
            nonce = secrets.token_bytes(12)
            enc = Cipher(algorithms.AES(self.key), modes.GCM(nonce)).encryptor()
            enc.authenticate_additional_data(f"qurate-snapshot-v1:{dbname}:{version_id}".encode())
            digest = hashlib.sha256()
            size = 0
            with self.fs.open_upload_stream_with_id(path, path) as stream:
                header = b"QSNAP1" + nonce
                stream.write(header)
                digest.update(header)
                size += len(header)
                while chunk := dump.read(1024 * 1024):
                    encrypted = enc.update(chunk)
                    stream.write(encrypted)
                    digest.update(encrypted)
                    size += len(encrypted)
                tail = enc.finalize() + enc.tag
                stream.write(tail)
                digest.update(tail)
                size += len(tail)
        return {"path": path, "bytes": size, "sha256": digest.hexdigest()}

    def delete(self, dbname, version_id):
        self.fs.delete(self.path(dbname, version_id))
