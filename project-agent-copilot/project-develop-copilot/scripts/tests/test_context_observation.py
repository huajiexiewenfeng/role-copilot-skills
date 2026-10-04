import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from pdc_context.observation import ObservationError, parse_json, validate_record
from pdc_context.observation_store import ObservationStore

SOURCE = {"kind": "agent_reported", "ref": "fixture:declared"}


def record(kind, record_id, payload, **changes):
    return {"schema_version": "pdc.observation-record.v0", "record_id": record_id,
            "kind": kind, "event_time": None, "source": dict(SOURCE),
            "supersedes": None, "payload": payload, **changes}


def task(task_ref="task:t1", **changes):
    return record("task", task_ref, {"task_ref": task_ref, "goal_version": "goal:v1",
        "goal_text": "CRUD follows MyBatis", "task_family": "crud",
        "applicability": "applicable", "basis_anchor_ids": [],
        "predecessor_task_ref": None, **changes})


def roster(tasks=("task:t1",), record_id="roster:r1", **changes):
    return record("roster", record_id, {"cohort_ref": "cohort:c", "revision": 1,
        "previous_roster_id": None, "rule_text": "Register tasks independently",
        "window_start": "2020-01-01T00:00:00.000Z", "window_end": "2030-01-01T00:00:00.000Z",
        "registration": "prospective", "entries": [{"task_ref": t, "inclusion": "included",
        "reason_anchor_ids": []} for t in tasks], **changes})


def attempt(ref="attempt:a1", task_ref="task:t1", **changes):
    return record("attempt", ref, {"task_ref": task_ref, "goal_version": "goal:v1",
        "retry_of_attempt_ref": None, "basis_anchor_ids": [], **changes})


def outcome(ref="outcome:o1", task_ref="task:t1", **changes):
    return record("outcome", ref, {"task_ref": task_ref, "task_attempt_ref": None,
        "goal_version": "goal:v1", "artifact_anchor_ids": [], "assertion": "success",
        "maturity": "due", "basis_anchor_ids": [], "resolves": [], **changes})


def intervention(ref="intervention:i1", task_ref="task:t1", **changes):
    return record("intervention", ref, {"task_ref": task_ref, "task_attempt_ref": None,
        "category": "clarification", "basis_anchor_ids": [], **changes})


def coverage(ref="coverage:c1", task_ref="task:t1", **changes):
    return record("coverage", ref, {"task_ref": task_ref, "domain": "intervention",
        "window_start": "2020-01-01T00:00:00.000Z", "window_end": "2030-01-01T00:00:00.000Z",
        "completeness": "unknown", "basis_anchor_ids": [], **changes})


def anchor_metadata(**changes):
    return {"kind": "other", "source": dict(SOURCE), "locator": "opaque:never-open",
            "declared_sha256": None, **changes}


class ValidationTest(unittest.TestCase):
    def test_copy_and_exact_fields(self):
        original = task()
        validated = validate_record(original)
        original["payload"]["goal_text"] = "changed"
        self.assertEqual(validated["payload"]["goal_text"], "CRUD follows MyBatis")
        for field in ("recorded_at", "request_sha256", "runtime_observed"):
            forged = task(); forged[field] = "forged"
            with self.subTest(field=field), self.assertRaises(ObservationError):
                validate_record(forged)

    def test_strict_input_and_budgets(self):
        invalid = [None, [], {**task(), "schema_version": "next"},
            {**task(), "source": {"kind": "runtime_observed", "ref": "x"}},
            {**task(), "record_id": "../unsafe"}, {**task(), "event_time": "2026-10-04"},
            task(goal_text="\0"), task(goal_text="x" * 4097), roster(revision=True),
            roster(revision=1.0), roster(tasks=("task:t1", "task:t1")),
            coverage(completeness="complete"), task(predecessor_task_ref=False)]
        for value in invalid:
            with self.subTest(value=str(value)[:80]), self.assertRaises(ObservationError):
                validate_record(value)
        value = task(goal_text="\U0001f600" * 4096)
        value["source"]["ref"] = "\U0001f600" * 512
        value["payload"]["basis_anchor_ids"] = ["a" + str(i) + "x" * 120 for i in range(64)]
        validate_record(value)
        too_large = roster(tasks=tuple("t" + str(i) for i in range(64)))
        for entry in too_large["payload"]["entries"]:
            entry["reason_anchor_ids"] = ["a" + str(i) + "x" * 120 for i in range(64)]
        with self.assertRaises(ObservationError) as caught: validate_record(too_large)
        self.assertEqual(caught.exception.code, "record_too_large")

    def test_json_duplicate_nonfinite_utf8_and_depth(self):
        for raw in [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1.5}', b'\xff',
                    b'[' * 30 + b'0' + b']' * 30, b'{"x":"\\ud800"}']:
            with self.subTest(raw=raw[:32]), self.assertRaises(ObservationError): parse_json(raw)

    def test_all_declared_payloads_and_categories(self):
        for value in [task(), roster(), attempt(), outcome(), coverage()]:
            self.assertEqual(validate_record(value), value)
        for category in ("project_correction", "clarification", "scope_change",
                         "approval_or_takeover", "unclassified"):
            validate_record(intervention(category=category))
        forged = record("run_association", "assoc:x", {})
        with self.assertRaises(ObservationError): validate_record(forged)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name); self.root = self.base / "project"; self.root.mkdir()
        self.obs = self.base / "obs"; self.evidence = self.base / "evidence"; self.trace = self.base / "trace"
        self.store = ObservationStore.create(self.obs, project_id="project:p", checkout_ref="checkout:c",
            project_root=self.root, evidence_state_dir=self.evidence, trace_dir=self.trace)
        self.addCleanup(self.store.close)

    def assert_code(self, code, fn, *args, **kwargs):
        with self.assertRaises(ObservationError) as caught: fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_tasks_need_no_trace_replay_is_immutable(self):
        first = self.store.append_record(task()); self.store.append_record(roster())
        self.assertEqual(first, self.store.append_record(task()))
        first["record"]["payload"]["goal_text"] = "mutated"
        self.assertEqual(self.store.get_record("task:t1")["record"]["payload"]["goal_text"], "CRUD follows MyBatis")
        self.assert_code("record_conflict", self.store.append_record, task(goal_text="changed"))
        self.assertFalse(self.trace.exists()); self.assertFalse(self.evidence.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_references_goal_lineage_and_roster_revisions(self):
        self.assert_code("missing_reference", self.store.append_record, roster())
        self.store.append_record(task()); self.store.append_record(task("task:t2", predecessor_task_ref="task:t1"))
        self.store.append_record(attempt()); self.store.append_record(attempt("attempt:a2", retry_of_attempt_ref="attempt:a1"))
        self.assert_code("record_conflict", self.store.append_record, attempt("attempt:bad", goal_version="goal:v2"))
        self.assert_code("record_conflict", self.store.append_record, attempt("attempt:bad", "task:t2", retry_of_attempt_ref="attempt:a1"))
        self.store.append_record(roster())
        self.assert_code("record_conflict", self.store.append_record, roster(record_id="roster:fork"))
        self.store.put_anchor("anchor:reason", anchor_metadata(), b"cancellation reason")
        revision = roster(record_id="roster:r2", revision=2, previous_roster_id="roster:r1",
            entries=[{"task_ref": "task:t1", "inclusion": "cancelled", "reason_anchor_ids": ["anchor:reason"]}])
        self.store.append_record(revision)
        self.assertEqual(self.store.get_record("roster:r1")["record"]["payload"]["entries"][0]["inclusion"], "included")
        self.assert_code("record_conflict", self.store.append_record,
            roster(record_id="roster:fork2", revision=2, previous_roster_id="roster:r1"))

    def test_claims_supersedes_and_resolves_preserve_history(self):
        self.store.append_record(task()); self.store.append_record(task("task:t2")); self.store.append_record(attempt())
        self.store.append_record(outcome()); self.store.append_record(outcome("outcome:o2", assertion="failure"))
        self.store.put_anchor("anchor:review", anchor_metadata(kind="human_feedback"), b"Reviewer declaration")
        resolved = outcome("outcome:o3", resolves=["outcome:o1", "outcome:o2"], basis_anchor_ids=["anchor:review"])
        self.store.append_record(resolved)
        self.assertEqual(self.store.get_record("outcome:o1")["record"]["payload"]["assertion"], "success")
        changed = intervention("intervention:i2"); changed["supersedes"] = "outcome:o1"
        self.assert_code("record_conflict", self.store.append_record, changed)
        self.assert_code("record_conflict", self.store.append_record, outcome("outcome:bad", "task:t2", task_attempt_ref="attempt:a1"))
        self.store.append_record(coverage()); self.store.append_record(intervention())

    def test_anchor_bytes_reference_only_and_unified_ids(self):
        body = "original\r\n\u4e2d\u6587".encode("utf-8"); digest = hashlib.sha256(body).hexdigest()
        meta = anchor_metadata(declared_sha256=digest)
        first = self.store.put_anchor("anchor:a", meta, body)
        self.assertEqual(self.store.read_anchor("anchor:a"), (first, body))
        self.assertEqual(first, self.store.put_anchor("anchor:a", meta, body))
        self.assertEqual(first["body_sha256"], digest); self.assertEqual(first["input_origin"], "caller_supplied")
        self.assert_code("anchor_conflict", self.store.put_anchor, "anchor:a", meta, None)
        reference = self.store.put_anchor("anchor:external", meta, None)
        self.assertEqual(reference["availability"], "external_reference"); self.assertIsNone(reference["body_sha256"])
        row = self.store.append_record(task()); self.assertEqual(row["seq"], 3)
        self.assert_code("record_conflict", self.store.append_record, task("anchor:a"))
        self.assert_code("anchor_conflict", self.store.put_anchor, "task:t1", meta, body)
        self.assert_code("invalid_anchor", self.store.put_anchor, "anchor:bad", meta, b"different")
        self.assert_code("invalid_anchor", self.store.put_anchor, "anchor:bad", anchor_metadata(), b'\xff')
        self.assert_code("anchor_too_large", self.store.put_anchor, "anchor:bad", anchor_metadata(), b'x' * 65537)

    def test_read_only_invalid_modes_and_missing_store_no_io(self):
        self.store.append_record(task())
        with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c") as history:
            self.assert_code("read_only", history.append_record, task("task:t2"))
            self.assert_code("read_only", history.put_anchor, "anchor:a", anchor_metadata(), None)
        class PoisonPath:
            def __fspath__(self): raise AssertionError("path must not be touched")
        for value in (None, 0, 0.0, "", [], {}, 1, "false"):
            self.assert_code("invalid_read_only", ObservationStore.open, PoisonPath(),
                project_id="project:p", checkout_ref="checkout:c", read_only=value)
        missing = self.base / "missing"
        self.assert_code("store_missing", ObservationStore.open, missing, project_id="project:p", checkout_ref="checkout:c")
        self.assertFalse(missing.exists())
        with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c", read_only=False) as writer:
            writer.append_record(task("task:t2"))

    def test_paths_bindings_foreign_files_and_historical_root(self):
        options = dict(project_id="project:p", checkout_ref="checkout:c", project_root=self.root,
                       evidence_state_dir=self.evidence, trace_dir=self.trace)
        for path in (self.root / "nested", self.base, self.evidence, self.trace):
            with self.assertRaises(ObservationError): ObservationStore.create(path, **options)
        foreign = self.base / "foreign"; foreign.mkdir(); (foreign / "keep").write_bytes(b"keep")
        self.assert_code("invalid_state_dir", ObservationStore.create, foreign, **options)
        self.assertEqual((foreign / "keep").read_bytes(), b"keep")
        with ObservationStore.create(self.obs, **options): pass
        self.assert_code("binding_conflict", ObservationStore.open, self.obs, project_id="other:p", checkout_ref="checkout:c")
        self.root.rmdir()
        with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c"): pass

    def test_lock_busy_and_rollback_no_half_anchor(self):
        db = sqlite3.connect(self.obs / "observation.sqlite3", isolation_level=None)
        self.addCleanup(db.close); db.execute("BEGIN IMMEDIATE")
        started = time.monotonic()
        self.assert_code("store_busy", self.store.append_record, task())
        self.assertLess(time.monotonic() - started, 2.0); db.execute("ROLLBACK")
        self.store.append_record(task())
        self.assert_code("missing_reference", self.store.append_record, task("task:bad", basis_anchor_ids=["missing:a"]))
        self.store.put_anchor("anchor:a", anchor_metadata(), b"safe")
        self.assertEqual(self.store.get_record("task:t1")["seq"], 1)
        self.assertEqual(self.store.read_anchor("anchor:a")[0]["seq"], 2)

    def test_corruption_schema_sequence_metadata_and_body(self):
        self.store.append_record(task()); self.store.put_anchor("anchor:a", anchor_metadata(), b"body")
        db = sqlite3.connect(self.obs / "observation.sqlite3"); self.addCleanup(db.close)
        db.execute("UPDATE anchors SET body=? WHERE item_id=?", (b"broken", "anchor:a")); db.commit()
        self.assert_code("store_corrupt", self.store.read_anchor, "anchor:a")
        db.execute("UPDATE entries SET content_sha256=? WHERE item_id=?", ("0" * 64, "task:t1")); db.commit()
        self.assert_code("store_corrupt", self.store.get_record, "task:t1")
        db.execute("PRAGMA user_version=9"); db.commit()
        self.assert_code("unsupported_schema", ObservationStore.open, self.obs, project_id="project:p", checkout_ref="checkout:c")

    def test_two_processes_one_immutable_append(self):
        script = '''import json,pathlib,sys,time
sys.path.insert(0,sys.argv[1])
from pdc_context.observation_store import ObservationStore
base=pathlib.Path(sys.argv[2]); n=sys.argv[3]
with ObservationStore.open(base/'obs',project_id='project:p',checkout_ref='checkout:c',read_only=False) as s:
 (base/('ready'+n)).write_bytes(b'ready'); end=time.monotonic()+10
 while not (base/'go').exists():
  if time.monotonic()>end: raise RuntimeError('handshake timeout')
  time.sleep(.01)
 result=s.append_record(json.loads(sys.argv[4])); print(json.dumps(result))
'''
        processes = [subprocess.Popen([sys.executable, "-B", "-c", script, str(SCRIPTS), str(self.base), str(n),
            json.dumps(task())], stdout=subprocess.PIPE, stderr=subprocess.PIPE) for n in (1, 2)]
        try:
            deadline = time.monotonic() + 10
            while not all((self.base / ("ready" + str(n))).exists() for n in (1, 2)):
                self.assertTrue(all(p.poll() is None for p in processes))
                self.assertLess(time.monotonic(), deadline); time.sleep(.01)
            (self.base / "go").write_bytes(b"go")
            outputs = []
            for proc in processes:
                stdout, stderr = proc.communicate(timeout=15)
                self.assertEqual(proc.returncode, 0, stderr); outputs.append(json.loads(stdout))
            self.assertEqual(outputs[0], outputs[1]); self.assertEqual(outputs[0]["seq"], 1)
            self.assertEqual(self.store.get_record("task:t1"), outputs[0])
        finally:
            for proc in processes:
                if proc.poll() is None: proc.kill()
                proc.communicate()

    def test_mid_transaction_failure_rolls_back_entry_and_body(self):
        def authorizer(action, table, *unused):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_INSERT and table == "anchors" else sqlite3.SQLITE_OK
        self.store._connection.set_authorizer(authorizer)
        try:
            self.assert_code("store_corrupt", self.store.put_anchor, "anchor:a", anchor_metadata(), b"body")
        finally:
            self.store._connection.set_authorizer(None)
        self.assert_code("missing_reference", self.store.read_anchor, "anchor:a")
        self.assertEqual(self.store.append_record(task())["seq"], 1)

    def test_unknown_structure_and_sequence_damage_rejected(self):
        self.store.append_record(task())
        db = sqlite3.connect(self.obs / "observation.sqlite3"); self.addCleanup(db.close)
        db.execute("CREATE VIEW foreign_view AS SELECT * FROM entries"); db.commit()
        self.assert_code("store_corrupt", self.store.get_record, "task:t1")
        db.execute("DROP VIEW foreign_view"); db.execute("UPDATE sqlite_sequence SET seq=9 WHERE name='entries'"); db.commit()
        self.assert_code("store_corrupt", self.store.get_record, "task:t1")

    def test_close_idempotent_context_preserves_exception(self):
        with self.assertRaisesRegex(RuntimeError, "caller failure"):
            with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c"):
                raise RuntimeError("caller failure")
        self.store.close(); self.store.close()
        self.assert_code("store_unavailable", self.store.get_record, "task:t1")


if __name__ == "__main__":
    unittest.main()
