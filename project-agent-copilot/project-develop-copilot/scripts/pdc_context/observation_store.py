"""Independent append-only observations; no implicit capture or business verdict."""
import hashlib
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from .observation import (ANCHOR_SCHEMA, COMMON, MAX_RECORD_BYTES, RECORD_SCHEMA, SNAPSHOT_SCHEMA,
    ObservationError, canonical_json, digest, exact, identifier, parse_json, require,
    timestamp, utc_now, validate_anchor, validate_link, validate_record)
from .records import EvidenceError
from .store import EvidenceStore
from .trace import TraceError, TraceStore, validate_request

APPLICATION_ID = 0x50444333
DATABASE_NAME = "observation.sqlite3"
SCHEMA = (
    "CREATE TABLE config(id INTEGER PRIMARY KEY CHECK(id=1),config_json TEXT NOT NULL,config_sha256 TEXT NOT NULL)",
    "CREATE TABLE entries(seq INTEGER PRIMARY KEY AUTOINCREMENT,item_id TEXT NOT NULL UNIQUE,entry_kind TEXT NOT NULL,recorded_at TEXT NOT NULL,input_sha256 TEXT NOT NULL,content_sha256 TEXT NOT NULL,input_json TEXT NOT NULL)",
    "CREATE TABLE records(item_id TEXT PRIMARY KEY REFERENCES entries(item_id),record_json TEXT NOT NULL)",
    "CREATE TABLE anchors(item_id TEXT PRIMARY KEY REFERENCES entries(item_id),anchor_json TEXT NOT NULL,body BLOB)",
)
CONFIG_KEYS = {"store_id", "project_id", "checkout_ref", "project_root", "observation_dir", "evidence_state_dir", "trace_dir"}
ANCHOR_KEYS = {"schema_version", "anchor_id", "project_id", "checkout_ref", "seq", "recorded_at", "input_sha256", "content_sha256", "metadata", "input_origin", "source_origin", "observed_scope", "availability", "body_sha256", "body_bytes"}


def _path(value, *, root=False):
    try:
        raw = os.fspath(value)
        require(type(raw) is str and raw and "\0" not in raw and Path(raw).is_absolute(), "invalid_state_dir")
        result = Path(raw).resolve(strict=root)
        if root: require(result.is_dir(), "invalid_state_dir")
        return Path(os.path.normcase(str(result)))
    except (OSError, RuntimeError, ValueError, TypeError) as error:
        if isinstance(error, ObservationError): raise
        raise ObservationError("invalid_state_dir") from error


def _separate(paths):
    for index, left in enumerate(paths):
        for right in paths[index + 1:]:
            require(not (left == right or left in right.parents or right in left.parents), "state_in_project")


def _sqlite_error(error):
    code = getattr(error, "sqlite_errorcode", 0) & 255
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED): return ObservationError("store_busy")
    if code in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL, sqlite3.SQLITE_READONLY):
        return ObservationError("store_unavailable")
    return ObservationError("store_corrupt")


def _anchor_content(value):
    return {k: v for k, v in value.items() if k not in ("seq", "recorded_at", "input_sha256", "content_sha256")}


class ObservationStore:
    def __init__(self, path, connection, config, read_only):
        self._path, self._connection, self._config, self._read_only = path, connection, config, read_only

    @classmethod
    def create(cls, observation_dir, *, project_id, checkout_ref, project_root, evidence_state_dir, trace_dir):
        identifier(project_id); identifier(checkout_ref)
        paths = [_path(observation_dir), _path(project_root, root=True), _path(evidence_state_dir), _path(trace_dir)]
        _separate(paths); obs, root, evidence, trace = paths
        options = {"project_id": project_id, "checkout_ref": checkout_ref, "project_root": str(root),
                   "observation_dir": str(obs), "evidence_state_dir": str(evidence), "trace_dir": str(trace)}
        try:
            if obs.exists():
                require(obs.is_dir(), "invalid_state_dir")
                names = {p.name for p in obs.iterdir()}
                require(not names - {DATABASE_NAME, DATABASE_NAME + "-journal", DATABASE_NAME + "-wal", DATABASE_NAME + "-shm"}, "invalid_state_dir")
                if names:
                    require(DATABASE_NAME in names, "invalid_state_dir")
                    store = cls.open(obs, project_id=project_id, checkout_ref=checkout_ref, read_only=False)
                    if any(store._config[k] != v for k, v in options.items()):
                        store.close(); raise ObservationError("binding_conflict")
                    return store
            else: obs.mkdir(parents=True)
            # Never replace a database created by a competing initializer.
            database = obs / DATABASE_NAME
            try:
                with database.open("xb"): pass
            except FileExistsError:
                return cls.create(obs, project_id=project_id, checkout_ref=checkout_ref, project_root=root,
                                  evidence_state_dir=evidence, trace_dir=trace)
            connection = sqlite3.connect(database, timeout=1, isolation_level=None)
            config = {"store_id": str(uuid.uuid4()), **options}
            try:
                connection.execute("PRAGMA foreign_keys=ON"); connection.execute("BEGIN IMMEDIATE")
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}"); connection.execute("PRAGMA user_version=1")
                for sql in SCHEMA: connection.execute(sql)
                connection.execute("INSERT INTO config VALUES(1,?,?)", (canonical_json(config).decode("utf-8"), digest(config)))
                connection.execute("COMMIT")
            finally:
                if connection.in_transaction: connection.execute("ROLLBACK")
                connection.close()
            return cls.open(obs, project_id=project_id, checkout_ref=checkout_ref, read_only=False)
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise ObservationError("store_unavailable") from error

    @classmethod
    def open(cls, observation_dir, *, project_id, checkout_ref, read_only=True):
        require(type(read_only) is bool, "invalid_read_only")
        identifier(project_id); identifier(checkout_ref); obs = _path(observation_dir)
        try:
            require(obs.is_dir() and (obs / DATABASE_NAME).is_file(), "store_missing")
            require(not {p.name for p in obs.iterdir()} - {DATABASE_NAME, DATABASE_NAME + "-journal", DATABASE_NAME + "-wal", DATABASE_NAME + "-shm"}, "invalid_state_dir")
            database = obs / DATABASE_NAME
            require(not database.is_symlink() and database.resolve() == database, "invalid_state_dir")
            connection = sqlite3.connect(database.as_uri() + ("?mode=ro" if read_only else "?mode=rw"), uri=True, timeout=1, isolation_level=None)
            connection.execute("PRAGMA foreign_keys=ON")
            store = cls(obs, connection, None, read_only)
            try:
                with store._transaction():
                    config = store._check()
                    require((config["project_id"], config["checkout_ref"]) == (project_id, checkout_ref), "binding_conflict")
                    store._config = config
            except (ObservationError, sqlite3.Error):
                connection.close(); raise
            return store
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        except OSError as error:
            raise ObservationError("store_unavailable") from error

    @contextmanager
    def _transaction(self, *, write=False):
        require(self._connection is not None, "store_unavailable")
        if write: require(not self._read_only, "read_only")
        try:
            self._connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            self._check()
            yield
            self._connection.execute("COMMIT")
        except sqlite3.Error as error:
            raise _sqlite_error(error) from error
        finally:
            if self._connection is not None and self._connection.in_transaction:
                self._connection.execute("ROLLBACK")

    def _check(self):
        connection = self._connection
        require(connection.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID and
                connection.execute("PRAGMA user_version").fetchone()[0] == 1, "unsupported_schema")
        schema = dict(connection.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name!='sqlite_sequence'"))
        expected = {sql.split('(')[0].split()[-1]: sql for sql in SCHEMA}
        require(schema == expected, "store_corrupt")
        require(connection.execute("SELECT 1 FROM sqlite_master WHERE type IN ('view','trigger') OR (type='index' AND sql IS NOT NULL)").fetchone() is None, "store_corrupt")
        require(connection.execute("PRAGMA foreign_key_check").fetchone() is None, "store_corrupt")
        rows = connection.execute("SELECT id,config_json,config_sha256 FROM config").fetchall()
        require(len(rows) == 1 and rows[0][0] == 1, "store_corrupt")
        require(type(rows[0][1]) is str and type(rows[0][2]) is str, "store_corrupt")
        config = parse_json(rows[0][1].encode("utf-8"), code="store_corrupt")
        exact(config, CONFIG_KEYS, "store_corrupt")
        require(digest(config) == rows[0][2] and canonical_json(config).decode("utf-8") == rows[0][1], "store_corrupt")
        try:
            require(str(uuid.UUID(config["store_id"])) == config["store_id"], "store_corrupt")
            identifier(config["project_id"]); identifier(config["checkout_ref"])
            paths = [Path(config[k]) for k in ("observation_dir", "project_root", "evidence_state_dir", "trace_dir")]
            require(all(p.is_absolute() and os.path.normcase(os.path.normpath(str(p))) == str(p) for p in paths), "store_corrupt")
            _separate(paths)
        except (ValueError, TypeError, AttributeError) as error:
            if isinstance(error, ObservationError) and error.code == "store_corrupt": raise
            raise ObservationError("store_corrupt") from error
        require(config["observation_dir"] == str(self._path) and (self._config is None or config == self._config), "store_corrupt")
        count, minimum, maximum = connection.execute("SELECT count(*),coalesce(min(seq),0),coalesce(max(seq),0) FROM entries").fetchone()
        require(count == maximum and minimum == (1 if count else 0), "store_corrupt")
        sequence = connection.execute("SELECT seq FROM sqlite_sequence WHERE name='entries'").fetchall()
        require(sequence == ([] if maximum == 0 else [(maximum,)]), "store_corrupt")
        require(connection.execute("SELECT count(*) FROM records").fetchone()[0] +
                connection.execute("SELECT count(*) FROM anchors").fetchone()[0] == count, "store_corrupt")
        require(connection.execute("SELECT 1 FROM entries e LEFT JOIN records r ON e.item_id=r.item_id LEFT JOIN anchors a ON e.item_id=a.item_id WHERE (e.entry_kind='record' AND (r.item_id IS NULL OR a.item_id IS NOT NULL)) OR (e.entry_kind='anchor' AND (a.item_id IS NULL OR r.item_id IS NOT NULL)) OR e.entry_kind NOT IN ('record','anchor') LIMIT 1").fetchone() is None, "store_corrupt")
        return config

    def _entry(self, item_id):
        row = self._connection.execute("SELECT seq,entry_kind,recorded_at,input_sha256,content_sha256,input_json FROM entries WHERE item_id=?", (item_id,)).fetchone()
        if row is None: return None
        seq, kind, stamp, input_sha, content_sha, raw = row
        require(type(seq) is int and seq >= 1 and kind in ("record", "anchor"), "store_corrupt")
        require(type(raw) is str and type(input_sha) is str and type(content_sha) is str, "store_corrupt")
        timestamp(stamp, code="store_corrupt")
        value = parse_json(raw.encode("utf-8"), code="store_corrupt")
        require(canonical_json(value).decode("utf-8") == raw and digest(value) == input_sha, "store_corrupt")
        if kind == "record":
            stored = self._connection.execute("SELECT record_json FROM records WHERE item_id=?", (item_id,)).fetchone()
            require(stored is not None and type(stored[0]) is str, "store_corrupt")
            record = parse_json(stored[0].encode("utf-8"), code="store_corrupt")
            try:
                self._validate_stored_record(record, value)
            except ObservationError as error: raise ObservationError("store_corrupt") from error
            require(record["record_id"] == item_id and digest(record) == content_sha and
                    canonical_json(record).decode("utf-8") == stored[0], "store_corrupt")
            return {"schema_version": "pdc.observation-envelope.v0", "project_id": self._config["project_id"],
                "checkout_ref": self._config["checkout_ref"], "seq": seq, "recorded_at": stamp,
                "input_sha256": input_sha, "content_sha256": content_sha, "source_origin": "caller_declared", "record": record}
        stored = self._connection.execute("SELECT anchor_json FROM anchors WHERE item_id=?", (item_id,)).fetchone()
        require(stored is not None and type(stored[0]) is str, "store_corrupt")
        anchor = parse_json(stored[0].encode("utf-8"), code="store_corrupt")
        exact(anchor, ANCHOR_KEYS, "store_corrupt")
        require((anchor["anchor_id"], anchor["seq"], anchor["recorded_at"], anchor["input_sha256"], anchor["content_sha256"],
                 anchor["project_id"], anchor["checkout_ref"]) ==
                (item_id, seq, stamp, input_sha, content_sha, self._config["project_id"], self._config["checkout_ref"]), "store_corrupt")
        try: validate_anchor(item_id, anchor["metadata"], None)
        except ObservationError as error: raise ObservationError("store_corrupt") from error
        require(anchor["schema_version"] == ANCHOR_SCHEMA and anchor["input_origin"] == "caller_supplied" and
                anchor["source_origin"] == "caller_declared" and digest(_anchor_content(anchor)) == content_sha and
                canonical_json(anchor).decode("utf-8") == stored[0], "store_corrupt")
        expected_input = {"anchor_id": item_id, "metadata": anchor["metadata"], "body_sha256": anchor["body_sha256"], "body_bytes": anchor["body_bytes"]}
        require(value == expected_input, "store_corrupt")
        if anchor["availability"] == "external_reference":
            require(anchor["observed_scope"] == "reference_only" and anchor["body_sha256"] is None and anchor["body_bytes"] is None, "store_corrupt")
        else:
            require(anchor["availability"] == "stored_text" and anchor["observed_scope"] == "stored_text_bytes_only" and
                    type(anchor["body_sha256"]) is str and len(anchor["body_sha256"]) == 64 and
                    type(anchor["body_bytes"]) is int and 0 <= anchor["body_bytes"] <= 65536, "store_corrupt")
        return anchor

    def _validate_stored_record(self, record, input_value):
        exact(record, COMMON, "store_corrupt")
        if record.get("kind") == "run_association":
            request = validate_link(input_value)
            exact(record, COMMON)
            payload = record["payload"]
            exact(payload, {"run_id", "roster_id", "association", "task_refs", "task_attempt_ref", "annotation_origin", "run_snapshot", "run_snapshot_sha256", "body_availability"})
            expected = {"schema_version": RECORD_SCHEMA, "record_id": request["record_id"], "kind": "run_association",
                        "event_time": request["event_time"], "source": request["source"], "supersedes": request["supersedes"], "payload": payload}
            require(record == expected and all(payload[k] == request[k] for k in ("run_id", "roster_id", "association", "task_refs", "task_attempt_ref")), "store_corrupt")
            require(payload["annotation_origin"] == "caller_declared" and payload["body_availability"] in ("available", "unavailable", "not_stored"), "store_corrupt")
            snapshot = payload["run_snapshot"]
            require(type(snapshot) is dict and snapshot.get("run_id") == request["run_id"] and digest(snapshot) == payload["run_snapshot_sha256"], "store_corrupt")
            try:
                run_request = validate_request(snapshot["request"])
            except (TraceError, KeyError) as error: raise ObservationError("store_corrupt") from error
            require((run_request["project_id"], run_request["checkout_ref"], run_request["project_root"]) ==
                    (self._config["project_id"], self._config["checkout_ref"], self._config["project_root"]), "store_corrupt")
            require(len(canonical_json(record)) <= MAX_RECORD_BYTES, "store_corrupt")
            return
        require(validate_record(record) == input_value, "store_corrupt")

    def _reference(self, item_id, kind):
        item = self._entry(item_id)
        require(item is not None, "missing_reference")
        require((kind == "anchor" and "metadata" in item) or
                (kind != "anchor" and "record" in item and item["record"]["kind"] == kind), "record_conflict")
        return item

    def _replay(self, item_id, input_value, kind):
        item = self._entry(item_id)
        if item is None: return None
        require((kind == "anchor") == ("metadata" in item) and item["input_sha256"] == digest(input_value),
                "anchor_conflict" if kind == "anchor" else "record_conflict")
        return item

    def _references(self, record):
        kind, payload = record["kind"], record["payload"]
        for key in ("basis_anchor_ids", "artifact_anchor_ids"):
            for ref in payload.get(key, []): self._reference(ref, "anchor")
        if kind == "task":
            if payload["predecessor_task_ref"] is not None: self._reference(payload["predecessor_task_ref"], "task")
        elif kind == "roster":
            for entry in payload["entries"]:
                self._reference(entry["task_ref"], "task")
                for ref in entry["reason_anchor_ids"]: self._reference(ref, "anchor")
                require(entry["inclusion"] in ("included", "unknown") or bool(entry["reason_anchor_ids"]), "record_conflict")
            prior = [self._entry(row[0])["record"] for row in self._connection.execute("SELECT item_id FROM records").fetchall()]
            prior = [r for r in prior if r["kind"] == "roster" and r["payload"]["cohort_ref"] == payload["cohort_ref"]]
            if not prior:
                require(payload["revision"] == 1 and payload["previous_roster_id"] is None, "record_conflict")
            else:
                latest = max(prior, key=lambda r: r["payload"]["revision"])
                self._reference(latest["record_id"], "roster")
                require(payload["previous_roster_id"] == latest["record_id"] and payload["revision"] == latest["payload"]["revision"] + 1, "record_conflict")
                material = {k:v for k,v in payload.items() if k not in ("revision", "previous_roster_id")}
                prior_material = {k:v for k,v in latest["payload"].items() if k not in ("revision", "previous_roster_id")}
                require(material == prior_material or any(entry["reason_anchor_ids"] for entry in payload["entries"]), "record_conflict")
        else:
            definition = self._reference(payload["task_ref"], "task")["record"]["payload"]
            if "goal_version" in payload: require(payload["goal_version"] == definition["goal_version"], "record_conflict")
            for key in ("task_attempt_ref", "retry_of_attempt_ref"):
                if payload.get(key) is not None:
                    attempt = self._reference(payload[key], "attempt")["record"]["payload"]
                    require(attempt["task_ref"] == payload["task_ref"] and attempt["goal_version"] == definition["goal_version"], "record_conflict")
            for ref in payload.get("resolves", []):
                previous = self._reference(ref, "outcome")["record"]["payload"]
                require(previous["task_ref"] == payload["task_ref"] and previous["goal_version"] == payload["goal_version"], "record_conflict")
        if record["supersedes"] is not None:
            previous = self._reference(record["supersedes"], kind)["record"]["payload"]
            entity = "cohort_ref" if kind == "roster" else "task_ref"
            require(previous[entity] == payload[entity], "record_conflict")
            if "goal_version" in payload: require(previous["goal_version"] == payload["goal_version"], "record_conflict")
            if kind == "coverage": require(previous["domain"] == payload["domain"], "record_conflict")

    def _insert(self, item_id, kind, value, content):
        cursor = self._connection.execute("INSERT INTO entries(item_id,entry_kind,recorded_at,input_sha256,content_sha256,input_json) VALUES(?,?,?,?,?,?)",
            (item_id, kind, utc_now(), digest(value), digest(content), canonical_json(value).decode("utf-8")))
        return cursor.lastrowid

    def append_record(self, value):
        value = validate_record(value)
        with self._transaction(write=True):
            old = self._replay(value["record_id"], value, "record")
            if old is not None: return old
            self._references(value)
            self._insert(value["record_id"], "record", value, value)
            self._connection.execute("INSERT INTO records VALUES(?,?)", (value["record_id"], canonical_json(value).decode("utf-8")))
            return self._entry(value["record_id"])

    def put_anchor(self, anchor_id, metadata, body):
        metadata = validate_anchor(anchor_id, metadata, body)
        body_sha = None if body is None else hashlib.sha256(body).hexdigest()
        body_bytes = None if body is None else len(body)
        value = {"anchor_id": anchor_id, "metadata": metadata, "body_sha256": body_sha, "body_bytes": body_bytes}
        with self._transaction(write=True):
            old = self._replay(anchor_id, value, "anchor")
            if old is not None:
                self._verify_body(old); return old
            content = {"schema_version": ANCHOR_SCHEMA, "anchor_id": anchor_id, "project_id": self._config["project_id"],
                "checkout_ref": self._config["checkout_ref"], "metadata": metadata, "input_origin": "caller_supplied",
                "source_origin": "caller_declared", "observed_scope": "reference_only" if body is None else "stored_text_bytes_only",
                "availability": "external_reference" if body is None else "stored_text", "body_sha256": body_sha, "body_bytes": body_bytes}
            seq = self._insert(anchor_id, "anchor", value, content)
            stamp = self._connection.execute("SELECT recorded_at FROM entries WHERE seq=?", (seq,)).fetchone()[0]
            result = {**content, "seq": seq, "recorded_at": stamp, "input_sha256": digest(value), "content_sha256": digest(content)}
            self._connection.execute("INSERT INTO anchors VALUES(?,?,?)", (anchor_id, canonical_json(result).decode("utf-8"), body))
            return self._entry(anchor_id)

    def _verify_body(self, anchor):
        body = self._connection.execute("SELECT body FROM anchors WHERE item_id=?", (anchor["anchor_id"],)).fetchone()[0]
        try: validate_anchor(anchor["anchor_id"], anchor["metadata"], body)
        except ObservationError as error: raise ObservationError("store_corrupt") from error
        require((body is None and anchor["body_sha256"] is None) or
                (type(body) is bytes and len(body) == anchor["body_bytes"] and hashlib.sha256(body).hexdigest() == anchor["body_sha256"]), "store_corrupt")
        return body

    def read_anchor(self, anchor_id):
        identifier(anchor_id)
        with self._transaction():
            anchor = self._reference(anchor_id, "anchor")
            return anchor, self._verify_body(anchor)

    def get_record(self, record_id):
        identifier(record_id)
        with self._transaction():
            result = self._entry(record_id)
            require(result is not None and "record" in result, "missing_reference")
            return result

    def link_run(self, request):
        request = validate_link(request)
        with self._transaction(write=True):
            previous = self._replay(request["record_id"], request, "record")
            if previous is not None: return previous
            roster = self._reference(request["roster_id"], "roster")["record"]["payload"]
            tasks = {entry["task_ref"] for entry in roster["entries"]}
            require(set(request["task_refs"]) <= tasks, "record_conflict")
            config = self._config
            try:
                with TraceStore.open(config["trace_dir"], evidence_state_dir=config["evidence_state_dir"],
                                     project_id=config["project_id"], checkout_ref=config["checkout_ref"], read_only=True) as trace:
                    require(trace.binding.project_root == config["project_root"], "binding_conflict")
                    run = trace.get_run(request["run_id"])
                    actual = run.as_dict()
            except TraceError as error:
                raise ObservationError("binding_conflict" if error.code == "binding_conflict" else "trace_unavailable") from error
            run_request = actual["request"]
            require((run_request["project_id"], run_request["checkout_ref"], run_request["project_root"]) ==
                    (config["project_id"], config["checkout_ref"], config["project_root"]), "binding_conflict")
            if request["association"] == "exclusive":
                task_ref = request["task_refs"][0]
                require(task_ref == run_request["task_ref"], "record_conflict")
                task = self._reference(task_ref, "task")["record"]["payload"]
                if run_request["task_attempt_ref"] is not None:
                    require(request["task_attempt_ref"] == run_request["task_attempt_ref"], "record_conflict")
                if request["task_attempt_ref"] is not None:
                    attempt = self._reference(request["task_attempt_ref"], "attempt")["record"]["payload"]
                    require((attempt["task_ref"], attempt["goal_version"]) == (task_ref, task["goal_version"]), "record_conflict")
            elif request["association"] == "shared" and run_request["task_ref"] in tasks:
                require(run_request["task_ref"] in request["task_refs"], "record_conflict")
            if request["supersedes"] is not None:
                old = self._reference(request["supersedes"], "run_association")["record"]["payload"]
                require(old["run_id"] == request["run_id"], "record_conflict")
            body_availability = "not_stored"
            if run.evidence_ref is not None:
                try:
                    with EvidenceStore.open(config["evidence_state_dir"], project_id=config["project_id"], checkout_ref=config["checkout_ref"]) as evidence:
                        evidence.read_context_pack(run.evidence_ref)
                    body_availability = "available"
                except EvidenceError:
                    body_availability = "unavailable"
            record = {"schema_version": RECORD_SCHEMA, "record_id": request["record_id"], "kind": "run_association",
                "event_time": request["event_time"], "source": request["source"], "supersedes": request["supersedes"],
                "payload": {k: request[k] for k in ("run_id", "roster_id", "association", "task_refs", "task_attempt_ref")}}
            record["payload"].update({"annotation_origin": "caller_declared", "run_snapshot": actual,
                "run_snapshot_sha256": digest(actual), "body_availability": body_availability})
            require(len(canonical_json(record)) <= MAX_RECORD_BYTES, "record_too_large")
            self._insert(record["record_id"], "record", request, record)
            self._connection.execute("INSERT INTO records VALUES(?,?)", (record["record_id"], canonical_json(record).decode("utf-8")))
            return self._entry(record["record_id"])

    def snapshot(self, *, data_cutoff=None):
        if data_cutoff is not None: timestamp(data_cutoff, code="invalid_snapshot")
        with self._transaction():
            now = utc_now()
            cutoff = now if data_cutoff is None else data_cutoff
            timestamp(cutoff, code="invalid_snapshot")
            require(cutoff <= now, "invalid_snapshot")
            high = self._connection.execute("SELECT coalesce(max(seq),0) FROM entries").fetchone()[0]
            frame = {"schema_version": SNAPSHOT_SCHEMA, "store_id": self._config["store_id"],
                "project_id": self._config["project_id"], "checkout_ref": self._config["checkout_ref"],
                "data_cutoff": cutoff, "high_water_seq": high}
            return {**frame, "snapshot_sha256": digest(frame)}

    def _validate_snapshot(self, snapshot):
        exact(snapshot, {"schema_version", "store_id", "project_id", "checkout_ref", "data_cutoff", "high_water_seq", "snapshot_sha256"}, "invalid_snapshot")
        require((snapshot["schema_version"], snapshot["store_id"], snapshot["project_id"], snapshot["checkout_ref"]) ==
                (SNAPSHOT_SCHEMA, self._config["store_id"], self._config["project_id"], self._config["checkout_ref"]), "invalid_snapshot")
        timestamp(snapshot["data_cutoff"], code="invalid_snapshot")
        high = snapshot["high_water_seq"]
        require(type(high) is int and high >= 0 and digest({k:v for k,v in snapshot.items() if k != "snapshot_sha256"}) == snapshot["snapshot_sha256"], "invalid_snapshot")
        require(high <= self._connection.execute("SELECT coalesce(max(seq),0) FROM entries").fetchone()[0], "invalid_snapshot")

    def _snapshot_view(self, snapshot):
        with self._transaction():
            self._validate_snapshot(snapshot)
            ids = self._connection.execute("SELECT item_id FROM entries WHERE seq<=? AND recorded_at<=? ORDER BY seq",
                (snapshot["high_water_seq"], snapshot["data_cutoff"])).fetchall()
            items = tuple(self._entry(row[0]) for row in ids)
            return tuple(item for item in items if "record" in item), tuple(item for item in items if "metadata" in item)

    def read_snapshot_records(self, snapshot):
        return self._snapshot_view(snapshot)[0]

    def close(self):
        if self._connection is not None:
            self._connection.close(); self._connection = None

    def __enter__(self): return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
