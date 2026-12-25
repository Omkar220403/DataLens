"""Private, process-local Parquet storage. Each ID acts as a bearer capability."""

import csv
import os
import secrets
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock
from time import monotonic

import duckdb

from app.services.duplicates import DuplicatePlan
from app.services.csv_validation import normalize_cell

DEMO = os.getenv("DATALENS_DEMO") == "1"
MAX_SESSIONS = 8
MAX_STORED = 64 * 1024**2
MAX_EXPORT = (64 if DEMO else 512) * 1024**2
MAX_UPLOAD = (10 if DEMO else 100) * 1024**2
IDLE_SECONDS = 900 if DEMO else 3600
ROOT = tempfile.TemporaryDirectory(prefix="datalens-")
slots = BoundedSemaphore(1 if DEMO else 2)
lock = Lock()
sessions: dict[str, "Session"] = {}


class StorageFull(Exception):
    """The demo cannot retain another dataset."""


def check_space(incoming: int = 0):
    # Caller holds the session lock. Recheck the actual Parquet size on admission.
    used = sum(session.stored_bytes for session in sessions.values())
    if len(sessions) >= MAX_SESSIONS or used >= MAX_STORED or incoming > MAX_STORED - used:
        raise StorageFull("Demo storage is full. Remove a dataset or try again in 15 minutes.")


class Session:
    def __init__(self):
        self.id = secrets.token_hex(24)
        self.path = Path(ROOT.name) / self.id
        if DEMO:
            expire()
            with lock:
                check_space()
        self.path.mkdir()
        self.last_used = monotonic()
        self.users = 0
        self.deleted = False
        self.header: list[str] = []
        self.stored_bytes = 0

    @property
    def parquet(self):
        return self.path / "data.parquet"

    def discard(self):
        with lock:
            sessions.pop(self.id, None)
            self.deleted = True
            idle = not self.users
        if idle:
            shutil.rmtree(self.path, ignore_errors=True)


def expire():
    with lock:
        stale = [s for s in sessions.values() if not s.users and monotonic() - s.last_used >= IDLE_SECONDS]
        for session in stale:
            sessions.pop(session.id)
            session.deleted = True
    for session in stale:
        shutil.rmtree(session.path, ignore_errors=True)


@contextmanager
def acquire(token: str):
    with lock:
        session = sessions.get(token)
        if session is None or (not session.users and monotonic() - session.last_used >= IDLE_SECONDS):
            raise LookupError("Dataset expired or removed. Upload the CSV again.")
        session.users += 1
    try:
        yield session
    finally:
        with lock:
            session.users -= 1
            session.last_used = monotonic()
            remove = session.deleted and not session.users
        if remove:
            shutil.rmtree(session.path, ignore_errors=True)


class Query:
    def __init__(self):
        self.cancelled = Event()
        self.db = None
        self.guard = Lock()

    def cancel(self):
        self.cancelled.set()
        with self.guard:
            if self.db is not None:
                self.db.interrupt()

    def check(self):
        if self.cancelled.is_set():
            raise InterruptedError("Request cancelled.")

    @contextmanager
    def connect(self, session: Session):
        while not slots.acquire(timeout=0.2):
            self.check()
        try:
            self.check()
            with tempfile.TemporaryDirectory(dir=session.path) as scratch:
                with duckdb.connect(config={
                    "threads": 1 if DEMO else 2, "memory_limit": "128MB" if DEMO else "256MB", "temp_directory": scratch,
                    "max_temp_directory_size": "128MB" if DEMO else "2GB", "allow_unsigned_extensions": False,
                }) as db:
                    with self.guard:
                        self.db = db
                    try:
                        self.check()
                        if session.parquet.exists():
                            db.read_parquet(str(session.parquet)).create_view("source")
                            db.execute("SET allowed_paths = [?]", [str(session.parquet)])
                            db.execute("SET enable_external_access=false")
                        yield db
                    finally:
                        with self.guard:
                            self.db = None
        finally:
            slots.release()


def ingest(session: Session, job: Query):
    path = session.path / "input.csv"
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = [s.strip() for s in next(csv.reader(stream, strict=True), [])]
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("Provide a UTF-8 CSV with a valid header.") from exc
    if not header or not all(header) or len(set(header)) != len(header) or len(header) > 2000:
        raise ValueError("Use a header with 1 to 2,000 distinct, nonempty names.")
    session.header = header
    # Generated names prevent collisions with reserved words and case-sensitive CSV names.
    names = [f"c{i}" for i in range(len(header))]
    schema = ",".join(f"'{name}':'VARCHAR'" for name in names)
    projection = ",".join(f"coalesce({name}, '') as {name}" for name in names)
    with job.connect(session) as db:
        db.execute(f"""
            COPY (SELECT row_number() OVER () AS rid, {projection}
                  FROM read_csv(?, columns={{{schema}}}, auto_detect=false, header=true,
                       delim=',', quote='"', escape='"', parallel=false, strict_mode=true,
                       max_line_size=2097152, buffer_size=8388608))
            TO ? (FORMAT PARQUET, COMPRESSION SNAPPY, ROW_GROUP_SIZE 65536)
        """, [str(path), str(session.parquet)])
    path.unlink()
    session.stored_bytes = session.parquet.stat().st_size
    with lock:
        if DEMO:
            check_space(session.stored_bytes)
        session.last_used = monotonic()
        sessions[session.id] = session


def column(header: list[str], name: str) -> str:
    if name not in header:
        raise ValueError("Select a column from the dataset.")
    return f"c{header.index(name)}"


def prepare(db, header, plan: DuplicatePlan | None):
    if plan is None:
        db.execute("CREATE VIEW records AS SELECT * FROM source")
        return
    keys = ",".join(f"c{i}" for i in plan.indices(header))
    db.execute(f"""CREATE TEMP TABLE keepers AS
                   SELECT min(rid) AS rid FROM source GROUP BY {keys}""")
    db.execute("CREATE VIEW records AS SELECT * FROM source SEMI JOIN keepers USING (rid)")


def populated(key: str) -> str:
    return f"CASE WHEN lower(trim({key}, E' \\t\\r\\n')) IN ('','na','n/a','null','nan') THEN NULL ELSE {key} END"


def quote(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Remove null bytes from your fill value.")
    return "'" + value.replace("'", "''") + "'"


def cell(key: str, fill: str | None) -> str:
    raw = populated(key)
    return raw if fill is None else f"coalesce({raw},{quote(fill)})"


def page(db, header, fills, offset=0, limit=10):
    cols = ",".join(f"c{i}" for i in range(len(header)))
    # Bound the sort to row numbers even for deep pages of wide datasets.
    rows = db.execute(f"""SELECT {cols} FROM records SEMI JOIN
        (SELECT rid FROM records ORDER BY rid LIMIT ? OFFSET ?) AS chosen USING (rid)
        ORDER BY rid""", [limit, offset]).fetchall()
    return [[normalize_cell(v) or fills.get(name) for v, name in zip(row, header)] for row in rows]
