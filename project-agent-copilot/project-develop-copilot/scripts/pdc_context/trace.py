import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .pack import ID_PATTERN, SHA256_PATTERN, SELECTION_KEYS, canonical_json
from .records import EvidenceError, EvidenceRef
from .store import EvidenceStore

REQUEST_SCHEMA = "pdc.query-capture-request.v0"
MAX_INPUT_BYTES = 1048576
MAX_METADATA_BYTES = 16384
APPLICATION_ID = 0x50444332
SCHEMA_VERSION = 1
DATABASE_NAME = "trace.sqlite3"
CODE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
REQUIRED = {"schema_version", "run_id", "project_id", "checkout_ref", "task_ref", "project_root", "selections"}
DEFAULTS = {"task_attempt_ref": None, "retry_of_run_id": None, "max_source_bytes": 1048576,
            "max_pack_bytes": 65536, "versions": {}}
FIELDS = {
    "config": ["id", "project_id", "evidence_state_dir"],
    "checkouts": ["checkout_ref", "project_root"],
    "runs": ["run_id", "checkout_ref", "request_sha256", "request_json"],
    "events": ["run_id", "seq", "event_id", "kind", "event_time", "recorded_at", "evidence_json", "error_code"],
}
SCHEMA = (
    "CREATE TABLE config(id INTEGER PRIMARY KEY CHECK(id=1),project_id TEXT NOT NULL,evidence_state_dir TEXT NOT NULL)",
    "CREATE TABLE checkouts(checkout_ref TEXT PRIMARY KEY,project_root TEXT NOT NULL)",
    "CREATE TABLE runs(run_id TEXT PRIMARY KEY,checkout_ref TEXT NOT NULL REFERENCES checkouts(checkout_ref),request_sha256 TEXT NOT NULL,request_json TEXT NOT NULL)",
    "CREATE TABLE events(run_id TEXT NOT NULL REFERENCES runs(run_id),seq INTEGER NOT NULL CHECK(seq IN (1,2)),event_id TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,event_time TEXT NOT NULL,recorded_at TEXT NOT NULL,evidence_json TEXT,error_code TEXT,PRIMARY KEY(run_id,seq))",
)


class TraceError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _id(value):
    if type(value) is not str or ID_PATTERN.fullmatch(value) is None:
        raise TraceError("invalid_id")


def _digest(value):
    return type(value) is str and SHA256_PATTERN.fullmatch(value) is not None


def _budget(value):
    if type(value) is not int or not 1 <= value < sys.maxsize:
        raise TraceError("invalid_budget")


def evidence_id_for(run_id):
    _id(run_id)
    return "capture:" + hashlib.sha256(run_id.encode("ascii")).hexdigest()


def _event_id(run_id, seq):
    return "event:" + hashlib.sha256(run_id.encode("ascii")).hexdigest() + ":" + str(seq)


@dataclass(frozen=True)
class TraceEvent:
    event_id: str
    run_id: str
    seq: int
    kind: str
    event_time: str
    recorded_at: str
    producer: str = field(default="pdc.query-capture", init=False)


@dataclass(frozen=True)
class ContextRun:
    request_json: str
    request_sha256: str
    events: tuple[TraceEvent, ...]
    evidence_ref: EvidenceRef | None = None
    error_code: str | None = None
    schema_version: str = field(default="pdc.context-run.v0", init=False)
    operation: str = field(default="query_pack_capture", init=False)
    observed_scope: str = field(default="selected_source_capture_and_storage", init=False)
    host_received: str = field(default="unknown", init=False)
    model_adoption: str = field(default="unknown", init=False)
    timing_scope: str = field(default="capture_call_only", init=False)
    versions_origin: str = field(default="caller_declared", init=False)

    @property
    def request(self):
        return json.loads(self.request_json)

    @property
    def run_id(self):
        return self.request["run_id"]

    @property
    def status(self):
        return "incomplete" if len(self.events) == 1 else self.events[1].kind

    def as_dict(self):
        value = asdict(self)
        value.pop("request_json")
        value["request"] = self.request
        value["run_id"] = self.run_id
        value["status"] = self.status
        value["capture_duration_ms"] = None
        if len(self.events) == 2:
            delta = (_time(self.events[1].event_time) - _time(self.events[0].event_time)).total_seconds()
            if delta >= 0:
                value["capture_duration_ms"] = int(delta * 1000)
        return value


def _time(value):
    if type(value) is not str or re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value) is None:
        raise TraceError("trace_corrupt")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise TraceError("trace_corrupt") from error


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _event(run_id, seq, kind, stamp):
    return TraceEvent(_event_id(run_id, seq), run_id, seq, kind, stamp, stamp)


def validate_request(value):
    if type(value) is not dict or not REQUIRED.issubset(value) or set(value) - REQUIRED - set(DEFAULTS):
        raise TraceError("invalid_request")
    request = {**DEFAULTS, **value}
    if request["schema_version"] != REQUEST_SCHEMA:
        raise TraceError("invalid_request")
    for key in ("run_id", "project_id", "checkout_ref", "task_ref"):
        _id(request[key])
    for key in ("task_attempt_ref", "retry_of_run_id"):
        if request[key] is not None:
            _id(request[key])
    for key in ("max_source_bytes", "max_pack_bytes"):
        _budget(request[key])
    root = request["project_root"]
    if type(root) is not str or not root or "\0" in root or not Path(root).is_absolute():
        raise TraceError("invalid_request")
    request["project_root"] = os.path.normcase(os.path.normpath(root))
    selections = request["selections"]
    if type(selections) is not list or len(selections) > 64:
        raise TraceError("invalid_request")
    for selection in selections:
        if type(selection) is not dict or set(selection) != SELECTION_KEYS:
            raise TraceError("invalid_request")
        relative = selection["source_path"]
        if (type(relative) is not str or not relative or "\\" in relative or ":" in relative
                or any(part in ("", ".", "..") for part in relative.split("/"))):
            raise TraceError("invalid_request")
        first, last = selection["start_line"], selection["end_line"]
        if type(first) is not int or type(last) is not int or first < 1 or last < first or not _digest(selection["expected_sha256"]):
            raise TraceError("invalid_request")
    versions = request["versions"]
    if type(versions) is not dict or set(versions) - {"pdc", "skill", "model"}:
        raise TraceError("invalid_request")
    if any(type(v) is not str or ID_PATTERN.fullmatch(v) is None for v in versions.values()):
        raise TraceError("invalid_request")
    try:
        raw = canonical_json(request)
        if len(raw) > MAX_INPUT_BYTES:
            raise TraceError("request_too_large")
        # Reserve the exact shape of a possible success terminal before any IO.
        ref = EvidenceRef(request["project_id"], request["checkout_ref"], evidence_id_for(request["run_id"]),
                          request["task_ref"], "f" * 64, request["max_pack_bytes"], "f" * 64)
        # Reserve duration digits too, across the supported timestamp range.
        events = (_event(request["run_id"], 1, "capture_started", "0001-01-01T00:00:00.000Z"),
                  _event(request["run_id"], 2, "pack_stored", "9999-12-31T23:59:59.999Z"))
        future = ContextRun(raw.decode("utf-8"), hashlib.sha256(raw).hexdigest(), events, ref)
        if len(canonical_json(future.as_dict())) > MAX_METADATA_BYTES:
            raise TraceError("metadata_too_large")
        return json.loads(raw)
    except (UnicodeError, ValueError, RecursionError) as error:
        if isinstance(error, TraceError):
            raise
        raise TraceError("invalid_request") from error


def _json(raw):
    if type(raw) is not str:
        raise TraceError("trace_corrupt")
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise TraceError("trace_corrupt")
            value[key] = item
        return value
    try:
        if len(raw.encode("utf-8")) > MAX_METADATA_BYTES:
            raise TraceError("trace_corrupt")
        return json.loads(raw, object_pairs_hook=unique)
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, TraceError):
            raise
        raise TraceError("trace_corrupt") from error


def _ref(value, request):
    fields = ("project_id", "checkout_ref", "evidence_id", "task_ref", "content_sha256", "content_bytes", "payload_sha256")
    if type(value) is not dict or not set(fields).issubset(value):
        raise TraceError("invalid_terminal")
    if any(type(value[k]) is not str or ID_PATTERN.fullmatch(value[k]) is None for k in fields[:4]):
        raise TraceError("invalid_terminal")
    if (not _digest(value["content_sha256"]) or not _digest(value["payload_sha256"])
            or type(value["content_bytes"]) is not int or not 1 <= value["content_bytes"] <= request["max_pack_bytes"]):
        raise TraceError("invalid_terminal")
    ref = EvidenceRef(**{key: value[key] for key in fields})
    if value != asdict(ref) or (ref.project_id, ref.checkout_ref, ref.task_ref, ref.evidence_id) != (
            request["project_id"], request["checkout_ref"], request["task_ref"], evidence_id_for(request["run_id"])):
        raise TraceError("invalid_terminal")
    return ref


def _sqlite_error(error):
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return TraceError("trace_busy")
    if code in (sqlite3.SQLITE_ERROR, sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_SCHEMA):
        return TraceError("trace_corrupt")
    return TraceError("trace_unavailable")


def _path(value):
    try:
        return Path(os.path.normcase(str(Path(value).resolve(strict=False))))
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        raise TraceError("invalid_trace_dir") from error


def _binding(evidence_state_dir, project_id, checkout_ref):
    try:
        with EvidenceStore.open(evidence_state_dir, project_id=project_id, checkout_ref=checkout_ref) as store:
            return store.binding
    except EvidenceError as error:
        raise TraceError(error.code) from error


def _separate(trace, evidence, binding):
    root = Path(binding.project_root)
    if trace.is_relative_to(root) or root.is_relative_to(trace):
        raise TraceError("trace_in_project")
    if trace.is_relative_to(evidence) or evidence.is_relative_to(trace):
        raise TraceError("trace_in_evidence")


def _connect(path, read_only):
    connection = sqlite3.connect(path.as_uri() + ("?mode=ro" if read_only else "?mode=rw"),
                                 uri=True, timeout=1.0, isolation_level=None)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _commit(connection):
    connection.commit()


@contextmanager
def _transaction(connection):
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield
        _commit(connection)
    finally:
        if connection.in_transaction:
            connection.rollback()


def _configuration(connection):
    if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise TraceError("trace_corrupt")
    if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise TraceError("unsupported_schema")
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables != set(FIELDS):
        raise TraceError("trace_corrupt")
    for table, fields in FIELDS.items():
        if [row[1] for row in connection.execute("PRAGMA table_info(" + table + ")")] != fields:
            raise TraceError("trace_corrupt")
    rows = connection.execute("SELECT id,project_id,evidence_state_dir FROM config").fetchall()
    if len(rows) != 1 or rows[0][0] != 1 or type(rows[0][1]) is not str or ID_PATTERN.fullmatch(rows[0][1]) is None:
        raise TraceError("trace_corrupt")
    stored_path = rows[0][2]
    if type(stored_path) is not str or not Path(stored_path).is_absolute() or os.path.normcase(os.path.normpath(stored_path)) != stored_path:
        raise TraceError("trace_corrupt")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise TraceError("trace_corrupt")
    return rows[0][1], stored_path


class TraceStore:
    def __init__(self, trace, evidence, binding, connection, read_only):
        self._trace, self._evidence = trace, evidence
        self.binding, self._connection, self._read_only = binding, connection, read_only

    @classmethod
    def create(cls, trace_dir, *, evidence_state_dir, project_id, checkout_ref):
        _id(project_id)
        _id(checkout_ref)
        binding = _binding(evidence_state_dir, project_id, checkout_ref)
        trace, evidence = _path(trace_dir), _path(evidence_state_dir)
        _separate(trace, evidence, binding)
        connection = None
        keep = False
        try:
            trace.mkdir(parents=True, exist_ok=True)
            if {p.name for p in trace.iterdir()} - {DATABASE_NAME, DATABASE_NAME + "-journal"}:
                raise TraceError("invalid_trace_dir")
            database = trace / DATABASE_NAME
            created = False
            try:
                fd = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
                created = True
            except FileExistsError:
                pass
            if database.is_symlink() or not database.is_file():
                raise TraceError("trace_corrupt")
            connection = _connect(database, False)
            with _transaction(connection):
                if created:
                    connection.execute("PRAGMA application_id=" + str(APPLICATION_ID))
                    connection.execute("PRAGMA user_version=" + str(SCHEMA_VERSION))
                    for sql in SCHEMA:
                        connection.execute(sql)
                    connection.execute("INSERT INTO config VALUES(1,?,?)", (project_id, str(evidence)))
                elif database.stat().st_size == 0:
                    raise TraceError("trace_busy")
                if _configuration(connection) != (project_id, str(evidence)):
                    raise TraceError("binding_conflict")
                row = connection.execute("SELECT project_root FROM checkouts WHERE checkout_ref=?", (checkout_ref,)).fetchone()
                if row is not None and row[0] != binding.project_root:
                    raise TraceError("binding_conflict")
                if row is None:
                    connection.execute("INSERT INTO checkouts VALUES(?,?)", (checkout_ref, binding.project_root))
            store = cls(trace, evidence, binding, connection, False)
            keep = True
            return store
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise TraceError("trace_unavailable") from error
        finally:
            if connection is not None and not keep:
                connection.close()

    @classmethod
    def open(cls, trace_dir, *, evidence_state_dir, project_id, checkout_ref, read_only=True):
        if type(read_only) is not bool:
            raise TraceError("invalid_read_only")
        _id(project_id)
        _id(checkout_ref)
        binding = _binding(evidence_state_dir, project_id, checkout_ref)
        trace, evidence = _path(trace_dir), _path(evidence_state_dir)
        _separate(trace, evidence, binding)
        database = trace / DATABASE_NAME
        if not database.exists():
            raise TraceError("trace_missing")
        if database.is_symlink() or not database.is_file():
            raise TraceError("trace_corrupt")
        connection = None
        keep = False
        try:
            connection = _connect(database, read_only)
            if _configuration(connection) != (project_id, str(evidence)):
                raise TraceError("binding_conflict")
            row = connection.execute("SELECT project_root FROM checkouts WHERE checkout_ref=?", (checkout_ref,)).fetchone()
            if row is None or row[0] != binding.project_root:
                raise TraceError("binding_conflict")
            store = cls(trace, evidence, binding, connection, read_only)
            keep = True
            return store
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise TraceError("trace_unavailable") from error
        finally:
            if connection is not None and not keep:
                connection.close()

    def _database(self, write=False):
        if self._connection is None:
            raise TraceError("trace_unavailable")
        if write and self._read_only:
            raise TraceError("trace_read_only")
        if _configuration(self._connection) != (self.binding.project_id, str(self._evidence)):
            raise TraceError("trace_corrupt")
        row = self._connection.execute("SELECT project_root FROM checkouts WHERE checkout_ref=?", (self.binding.checkout_ref,)).fetchone()
        if row is None or row[0] != self.binding.project_root:
            raise TraceError("trace_corrupt")
        return self._connection

    def _get_run(self, connection, run_id):
        row = connection.execute("SELECT checkout_ref,request_sha256,request_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise TraceError("run_missing")
        try:
            request = validate_request(_json(row[2]))
            raw = canonical_json(request)
            if (row[0], request["run_id"], request["project_id"], request["checkout_ref"], request["project_root"]) != (
                    self.binding.checkout_ref, run_id, self.binding.project_id, self.binding.checkout_ref, self.binding.project_root):
                raise TraceError("trace_corrupt")
            if raw.decode("utf-8") != row[2] or hashlib.sha256(raw).hexdigest() != row[1]:
                raise TraceError("trace_corrupt")
            rows = connection.execute("SELECT seq,event_id,kind,event_time,recorded_at,evidence_json,error_code FROM events WHERE run_id=? ORDER BY seq", (run_id,)).fetchall()
            if not 1 <= len(rows) <= 2:
                raise TraceError("trace_corrupt")
            events, ref, code = [], None, None
            for index, event in enumerate(rows, 1):
                seq, event_id, kind, event_time, recorded_at, evidence_json, error_code = event
                if seq != index or event_id != _event_id(run_id, index):
                    raise TraceError("trace_corrupt")
                _time(event_time)
                _time(recorded_at)
                if index == 1:
                    if kind != "capture_started" or evidence_json is not None or error_code is not None:
                        raise TraceError("trace_corrupt")
                elif kind == "pack_stored" and error_code is None:
                    ref = _ref(_json(evidence_json), request)
                elif kind == "capture_failed" and evidence_json is None and type(error_code) is str and CODE_PATTERN.fullmatch(error_code):
                    code = error_code
                else:
                    raise TraceError("trace_corrupt")
                events.append(TraceEvent(event_id, run_id, seq, kind, event_time, recorded_at))
            run = ContextRun(row[2], row[1], tuple(events), ref, code)
            if len(canonical_json(run.as_dict())) > MAX_METADATA_BYTES:
                raise TraceError("trace_corrupt")
            return run
        except (TraceError, ValueError, TypeError, UnicodeError, RecursionError) as error:
            raise TraceError("trace_corrupt") from error

    def begin_run(self, request):
        request = validate_request(request)
        if (request["project_id"], request["checkout_ref"], request["project_root"]) != (
                self.binding.project_id, self.binding.checkout_ref, self.binding.project_root):
            raise TraceError("binding_conflict")
        raw = canonical_json(request)
        digest = hashlib.sha256(raw).hexdigest()
        try:
            connection = self._database(write=True)
            with _transaction(connection):
                row = connection.execute("SELECT request_sha256 FROM runs WHERE run_id=?", (request["run_id"],)).fetchone()
                if row is not None:
                    if row[0] != digest:
                        raise TraceError("run_conflict")
                    self._get_run(connection, request["run_id"])
                    return False
                connection.execute("INSERT INTO runs VALUES(?,?,?,?)", (request["run_id"], request["checkout_ref"], digest, raw.decode("utf-8")))
                stamp = _now()
                connection.execute("INSERT INTO events VALUES(?,?,?,?,?,?,NULL,NULL)",
                                   (request["run_id"], 1, _event_id(request["run_id"], 1), "capture_started", stamp, stamp))
            return True
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise TraceError("trace_unavailable") from error

    def get_run(self, run_id):
        _id(run_id)
        try:
            return self._get_run(self._database(), run_id)
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error

    def finish_run(self, run_id, *, evidence_ref=None, error_code=None):
        _id(run_id)
        if (evidence_ref is None) == (error_code is None):
            raise TraceError("invalid_terminal")
        if error_code is not None and (type(error_code) is not str or CODE_PATTERN.fullmatch(error_code) is None):
            raise TraceError("invalid_terminal")
        try:
            connection = self._database(write=True)
            with _transaction(connection):
                run = self._get_run(connection, run_id)
                ref = None
                if evidence_ref is not None:
                    if type(evidence_ref) is not EvidenceRef:
                        raise TraceError("invalid_terminal")
                    ref = _ref(asdict(evidence_ref), run.request)
                    with EvidenceStore.open(self._evidence, project_id=self.binding.project_id, checkout_ref=self.binding.checkout_ref) as evidence:
                        evidence.read_context_pack(ref)
                if run.status != "incomplete":
                    if (run.evidence_ref, run.error_code) != (ref, error_code):
                        raise TraceError("run_conflict")
                    return
                stamp = _now()
                kind = "pack_stored" if ref is not None else "capture_failed"
                raw = canonical_json(asdict(ref)).decode("utf-8") if ref is not None else None
                connection.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)", (run_id, 2, _event_id(run_id, 2), kind, stamp, stamp, raw, error_code))
            return None
        except EvidenceError as error:
            raise TraceError(error.code) from error
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise TraceError("trace_unavailable") from error

    def close(self):
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
