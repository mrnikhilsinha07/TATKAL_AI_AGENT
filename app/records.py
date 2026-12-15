"""Authenticated saved journeys. Determinism preserves the existing UNIQUE constraint."""

import os
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV


class RecordError(Exception):
    """Missing or damaged local encryption material."""


class Records:
    def __init__(self, db):
        path = Path(os.getenv("TATKAL_DB", "journey.db") + ".key")
        db.execute(
            "CREATE TABLE IF NOT EXISTS journey_keys(id INTEGER PRIMARY KEY, check_value BLOB)"
        )
        row = db.execute("SELECT check_value FROM journey_keys WHERE id=1").fetchone()
        try:
            if not row and not path.exists():
                with os.fdopen(
                    os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as stream:
                    stream.write(AESSIV.generate_key(bit_length=512))
                    stream.flush()
                    os.fsync(stream.fileno())
            if path.is_symlink() or path.stat().st_size != 64:
                raise RecordError
            self.cipher = AESSIV(path.read_bytes())
            check = self.cipher.encrypt(b"v1", [b"tatkal-key"])
            if row:
                if row[0] != check:
                    raise RecordError
                return
            # The caller holds a write transaction. Preserve IDs and order.
            for key, raw in db.execute("SELECT id,data FROM journeys").fetchall():
                db.execute(
                    "UPDATE journeys SET data=? WHERE id=?", (self.seal(raw), key)
                )
            db.execute("INSERT INTO journey_keys VALUES(1,?)", (check,))
        except (OSError, ValueError, AttributeError) as exc:
            raise RecordError from exc

    def seal(self, raw):
        return self.cipher.encrypt(raw.encode(), [b"tatkal-journey-v1"])

    def read(self, token):
        try:
            return self.cipher.decrypt(token, [b"tatkal-journey-v1"]).decode()
        except (InvalidTag, TypeError, ValueError) as exc:
            raise RecordError from exc
