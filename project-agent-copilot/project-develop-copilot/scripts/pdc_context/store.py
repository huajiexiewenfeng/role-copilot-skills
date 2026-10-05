import hashlib
import json
import os
import sqlite3
import stat
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from .evidence import _check_budget, _valid_digest, _valid_id, validate_context_pack
from .pack import canonical_json
from .records import EvidenceError, EvidenceRef, ProjectBinding

APPLICATION_ID = 0x50444331
SCHEMA_VERSION = 1
DATABASE_NAME = "store.sqlite3"
SCHEMA = (
    "CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1), project_id TEXT NOT NULL, max_evidence_bytes INTEGER NOT NULL)",
    "CREATE TABLE checkouts (checkout_ref TEXT PRIMARY KEY, project_root TEXT NOT NULL)",
    "CREATE TABLE evidence (evidence_id TEXT PRIMARY KEY, checkout_ref TEXT NOT NULL REFERENCES checkouts(checkout_ref), ref_json TEXT NOT NULL)",
)
TABLE_FIELDS = {
    "config": ["id", "project_id", "max_evidence_bytes"],
    "checkouts": ["checkout_ref", "project_root"],
    "evidence": ["evidence_id", "checkout_ref", "ref_json"],
}
REF_VALUES = ("project_id", "checkout_ref", "evidence_id", "task_ref", "content_sha256", "content_bytes", "payload_sha256")


def _id(value) -> None:
    if not _valid_id(value):
        raise EvidenceError("invalid_id")


def _state_path(value, *, existing=False) -> Path:
    try:
        path = Path(value).resolve(strict=existing)
        if path.exists() and not path.is_dir():
            raise EvidenceError("invalid_state_dir")
        return path
    except FileNotFoundError as error:
        raise EvidenceError("store_missing" if existing else "invalid_state_dir") from error
    except (OSError, TypeError, ValueError, RuntimeError) as error:
        if isinstance(error, EvidenceError):
            raise
        raise EvidenceError("invalid_state_dir") from error


def _project_root(value) -> str:
    try:
        path = Path(value).resolve(strict=True)
        if not path.is_dir():
            raise EvidenceError("invalid_project_root")
        return os.path.normcase(str(path))
    except (OSError, TypeError, ValueError, RuntimeError) as error:
        if isinstance(error, EvidenceError):
            raise
        raise EvidenceError("invalid_project_root") from error


def _separate(state: Path, root: str) -> None:
    project = Path(root)
    if state.is_relative_to(project) or project.is_relative_to(state):
        raise EvidenceError("state_in_project")


def _sqlite_error(error) -> EvidenceError:
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return EvidenceError("store_busy")
    if code in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_SCHEMA, sqlite3.SQLITE_ERROR):
        return EvidenceError("store_corrupt")
    return EvidenceError("store_unavailable")


def _connect(path: Path, read_only: bool):
    connection = sqlite3.connect(
        path.as_uri() + ("?mode=ro" if read_only else "?mode=rw"),
        uri=True, timeout=1.0, isolation_level=None,
    )
    try:
        connection.execute("PRAGMA foreign_keys=ON")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _commit(connection) -> None:
    connection.commit()


@contextmanager
def _write_transaction(connection):
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield
        _commit(connection)
    finally:
        if connection.in_transaction:
            connection.rollback()


def _configuration(connection):
    if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise EvidenceError("store_corrupt")
    if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise EvidenceError("unsupported_schema")
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables != set(TABLE_FIELDS):
        raise EvidenceError("store_corrupt")
    for table, fields in TABLE_FIELDS.items():
        if [row[1] for row in connection.execute("PRAGMA table_info(" + table + ")")] != fields:
            raise EvidenceError("store_corrupt")
    rows = connection.execute("SELECT id,project_id,max_evidence_bytes FROM config").fetchall()
    if len(rows) != 1 or rows[0][0] != 1 or not _valid_id(rows[0][1]):
        raise EvidenceError("store_corrupt")
    try:
        _check_budget(rows[0][2])
    except EvidenceError as error:
        raise EvidenceError("store_corrupt") from error
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise EvidenceError("store_corrupt")
    return rows[0][1], rows[0][2]


def _binding(connection, state, project_id, checkout_ref):
    row = connection.execute("SELECT project_root FROM checkouts WHERE checkout_ref=?", (checkout_ref,)).fetchone()
    if row is None:
        raise EvidenceError("binding_conflict")
    root = row[0]
    if type(root) is not str or not Path(root).is_absolute() or os.path.normcase(os.path.normpath(root)) != root:
        raise EvidenceError("store_corrupt")
    _separate(state, root)
    # Historical paths are validated lexically, never resolved against current source.
    return ProjectBinding(project_id, checkout_ref, root)


def _ref_object(value):
    if type(value) is not dict or not set(REF_VALUES).issubset(value):
        raise EvidenceError("invalid_evidence_ref")
    if (
        not all(_valid_id(value[key]) for key in REF_VALUES[:4])
        or not _valid_digest(value["content_sha256"]) or not _valid_digest(value["payload_sha256"])
        or type(value["content_bytes"]) is not int or value["content_bytes"] < 1
    ):
        raise EvidenceError("invalid_evidence_ref")
    ref = EvidenceRef(**{key: value[key] for key in REF_VALUES})
    if value != asdict(ref):
        raise EvidenceError("invalid_evidence_ref")
    return ref


def _stored_ref(raw):
    if type(raw) is not str:
        raise EvidenceError("store_corrupt")
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise EvidenceError("store_corrupt")
            value[key] = item
        return value
    try:
        value = json.loads(raw, object_pairs_hook=unique)
        return _ref_object(value)
    except (EvidenceError, ValueError, TypeError, RecursionError) as error:
        raise EvidenceError("store_corrupt") from error


def _body_path(state, ref):
    directory = state / "bodies"
    if directory.is_symlink():
        raise EvidenceError("evidence_corrupt")
    return directory / (ref.content_sha256 + ".pack")


def _read_body(state, ref, limit):
    path = _body_path(state, ref)
    try:
        if path.is_symlink():
            raise EvidenceError("evidence_corrupt")
        if not stat.S_ISREG(path.stat().st_mode):
            raise EvidenceError("evidence_corrupt")
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size != ref.content_bytes or before.st_size > limit:
                raise EvidenceError("evidence_corrupt")
            raw = stream.read(min(ref.content_bytes, before.st_size) + 1)
            after = os.fstat(stream.fileno())
    except FileNotFoundError as error:
        raise EvidenceError("evidence_missing") from error
    except OSError as error:
        raise EvidenceError("store_unavailable") from error
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise EvidenceError("evidence_corrupt")
    if len(raw) != ref.content_bytes or hashlib.sha256(raw).hexdigest() != ref.content_sha256:
        raise EvidenceError("evidence_corrupt")
    try:
        descriptor = validate_context_pack(raw, max_bytes=limit)
    except EvidenceError as error:
        raise EvidenceError("evidence_corrupt") from error
    if (descriptor.project_id, descriptor.task_ref, descriptor.payload_sha256) != (ref.project_id, ref.task_ref, ref.payload_sha256):
        raise EvidenceError("evidence_corrupt")
    return raw


def _publish_body(state, ref, emitted):
    target = _body_path(state, ref)
    if target.exists():
        return
    descriptor, temporary = tempfile.mkstemp(prefix=".pack-", dir=target.parent)
    # Failures may retain this temporary file or an unreferenced complete body.
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(emitted)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.link(temporary, target)
    except FileExistsError:
        pass
    Path(temporary).unlink()


class EvidenceStore:
    def __init__(self, state, connection, binding, limit, read_only):
        self._state = state
        self._connection = connection
        self._binding = binding
        self._limit = limit
        self._read_only = read_only

    @property
    def binding(self) -> ProjectBinding:
        return self._binding

    @classmethod
    def create(cls, state_dir: Path, *, project_id: str, checkout_ref: str,
               project_root: Path, max_evidence_bytes: int = 65536):
        _id(project_id)
        _id(checkout_ref)
        _check_budget(max_evidence_bytes)
        root = _project_root(project_root)
        state = _state_path(state_dir)
        _separate(state, root)
        connection = None
        keep_connection = False
        try:
            state.mkdir(parents=True, exist_ok=True)
            children = {path.name for path in state.iterdir()}
            database = state / DATABASE_NAME
            if children - {DATABASE_NAME, DATABASE_NAME + "-journal", "bodies"} or (children and not database.exists()):
                raise EvidenceError("invalid_state_dir")
            created = False
            try:
                fd = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
                created = True
            except FileExistsError:
                pass
            if database.is_symlink() or not database.is_file():
                raise EvidenceError("store_corrupt")
            if created:
                (state / "bodies").mkdir(exist_ok=True)
            elif (state / "bodies").is_symlink():
                raise EvidenceError("store_corrupt")
            connection = _connect(database, False)
            with _write_transaction(connection):
                if created:
                    connection.execute("PRAGMA application_id=" + str(APPLICATION_ID))
                    connection.execute("PRAGMA user_version=" + str(SCHEMA_VERSION))
                    for sql in SCHEMA:
                        connection.execute(sql)
                    connection.execute("INSERT INTO config VALUES(1,?,?)", (project_id, max_evidence_bytes))
                    connection.execute("INSERT INTO checkouts VALUES(?,?)", (checkout_ref, root))
                elif database.stat().st_size == 0:
                    # Another creator may hold the exclusive reservation; never initialize its file.
                    raise EvidenceError("store_busy")
                existing_project, limit = _configuration(connection)
                if (existing_project, limit) != (project_id, max_evidence_bytes):
                    raise EvidenceError("binding_conflict")
                binding = _binding(connection, state, project_id, checkout_ref)
                if binding.project_root != root:
                    raise EvidenceError("binding_conflict")
            store = cls(state, connection, binding, limit, False)
            keep_connection = True
            return store
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise EvidenceError("store_unavailable") from error
        finally:
            if connection is not None and not keep_connection:
                connection.close()

    @classmethod
    def open(cls, state_dir: Path, *, project_id: str, checkout_ref: str, read_only: bool = True):
        if type(read_only) is not bool:
            raise EvidenceError("invalid_read_only")
        _id(project_id)
        _id(checkout_ref)
        state = _state_path(state_dir, existing=True)
        database = state / DATABASE_NAME
        if not database.exists():
            raise EvidenceError("store_missing")
        if database.is_symlink() or not database.is_file():
            raise EvidenceError("store_corrupt")
        connection = None
        keep_connection = False
        try:
            connection = _connect(database, read_only)
            existing_project, limit = _configuration(connection)
            if existing_project != project_id:
                raise EvidenceError("binding_conflict")
            binding = _binding(connection, state, project_id, checkout_ref)
            store = cls(state, connection, binding, limit, read_only)
            keep_connection = True
            return store
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        finally:
            if connection is not None and not keep_connection:
                connection.close()

    def _database(self, *, write=False):
        if self._connection is None:
            raise EvidenceError("store_unavailable")
        if write and self._read_only:
            raise EvidenceError("store_read_only")
        return self._connection

    def _check_current(self, connection):
        if _configuration(connection) != (self.binding.project_id, self._limit):
            raise EvidenceError("store_corrupt")
        if _binding(connection, self._state, self.binding.project_id, self.binding.checkout_ref) != self.binding:
            raise EvidenceError("store_corrupt")

    def bind_checkout(self, checkout_ref: str, project_root: Path) -> ProjectBinding:
        _id(checkout_ref)
        root = _project_root(project_root)
        _separate(self._state, root)
        connection = self._database(write=True)
        try:
            with _write_transaction(connection):
                self._check_current(connection)
                row = connection.execute("SELECT project_root FROM checkouts WHERE checkout_ref=?", (checkout_ref,)).fetchone()
                if row is not None and row[0] != root:
                    raise EvidenceError("binding_conflict")
                if row is None:
                    connection.execute("INSERT INTO checkouts VALUES(?,?)", (checkout_ref, root))
            return ProjectBinding(self.binding.project_id, checkout_ref, root)
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error

    def put_context_pack(self, evidence_id: str, pack_bytes: bytes) -> EvidenceRef:
        _id(evidence_id)
        descriptor = validate_context_pack(pack_bytes, max_bytes=self._limit)
        if descriptor.project_id != self.binding.project_id:
            raise EvidenceError("binding_conflict")
        ref = EvidenceRef(
            project_id=descriptor.project_id, checkout_ref=self.binding.checkout_ref,
            evidence_id=evidence_id, task_ref=descriptor.task_ref,
            content_sha256=descriptor.content_sha256, content_bytes=descriptor.content_bytes,
            payload_sha256=descriptor.payload_sha256,
        )
        connection = self._database(write=True)
        try:
            with _write_transaction(connection):
                self._check_current(connection)
                row = connection.execute("SELECT checkout_ref,ref_json FROM evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
                if row is not None:
                    existing = _stored_ref(row[1])
                    if existing != ref or row[0] != ref.checkout_ref:
                        raise EvidenceError("evidence_conflict")
                else:
                    _publish_body(self._state, ref, pack_bytes)
                if _read_body(self._state, ref, self._limit) != pack_bytes:
                    raise EvidenceError("evidence_conflict")
                if row is None:
                    connection.execute("INSERT INTO evidence VALUES(?,?,?)", (evidence_id, ref.checkout_ref, canonical_json(asdict(ref)).decode("utf-8")))
            return ref
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise EvidenceError("store_unavailable") from error

    def read_context_pack(self, ref: EvidenceRef) -> bytes:
        if type(ref) is not EvidenceRef:
            raise EvidenceError("invalid_evidence_ref")
        validated = _ref_object(asdict(ref))
        if (validated.project_id, validated.checkout_ref) != (self.binding.project_id, self.binding.checkout_ref) or validated.content_bytes > self._limit:
            raise EvidenceError("invalid_evidence_ref")
        connection = self._database()
        try:
            self._check_current(connection)
            row = connection.execute("SELECT checkout_ref,ref_json FROM evidence WHERE evidence_id=?", (ref.evidence_id,)).fetchone()
            if row is None:
                raise EvidenceError("evidence_missing")
            existing = _stored_ref(row[1])
            if row[0] != existing.checkout_ref:
                raise EvidenceError("store_corrupt")
            if existing != ref:
                raise EvidenceError("invalid_evidence_ref")
            return _read_body(self._state, ref, self._limit)
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self):
        self._database()
        return self

    def __exit__(self, *exception):
        self.close()
