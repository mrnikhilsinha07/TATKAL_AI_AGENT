"""Shared local SQLite connection policy."""

from contextlib import closing, contextmanager
import os
import sqlite3


@contextmanager
def connection():
    path = os.getenv("TATKAL_DB", "journey.db")
    if os.name == "posix" and path != ":memory:":
        try:
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                if os.fstat(fd).st_mode & 0o077:
                    os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        except OSError as error:
            raise sqlite3.OperationalError("Cannot secure local database") from error
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        yield db
