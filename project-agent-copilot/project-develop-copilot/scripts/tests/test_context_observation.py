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
        # Match the canonical checkout binding even when Windows TEMP uses an 8.3 alias.
        self.base = Path(self.temp.name).resolve(strict=True)
        self.root = self.base / "project"
        self.root.mkdir()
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

    def test_material_roster_revision_keeps_basis(self):
        self.store.append_record(task()); self.store.append_record(task("task:t2")); self.store.append_record(roster())
        revision = roster(("task:t1","task:t2"), record_id="roster:r2", revision=2, previous_roster_id="roster:r1")
        self.assert_code("record_conflict", self.store.append_record, revision)
        self.store.put_anchor("anchor:revision", anchor_metadata(), b"declared revision basis")
        revision["payload"]["entries"][1]["reason_anchor_ids"] = ["anchor:revision"]
        self.store.append_record(revision)
        self.assertEqual(len(self.store.get_record("roster:r1")["record"]["payload"]["entries"]), 1)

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

    def test_corrupt_sqlite_text_column_types_have_stable_errors(self):
        self.store.append_record(task()); self.store.put_anchor("anchor:a", anchor_metadata(), b"body")
        db = sqlite3.connect(self.obs / "observation.sqlite3"); self.addCleanup(db.close)
        for table, column, fn, ref in (("config","config_json",self.store.get_record,"task:t1"),
            ("entries","input_json",self.store.get_record,"task:t1"),
            ("records","record_json",self.store.get_record,"task:t1"),
            ("anchors","anchor_json",self.store.read_anchor,"anchor:a")):
            with self.subTest(table=table):
                where = "id=1" if table == "config" else "item_id='" + ref + "'"
                old = db.execute("SELECT " + column + " FROM " + table + " WHERE " + where).fetchone()[0]
                try:
                    db.execute("UPDATE " + table + " SET " + column + "=? WHERE " + where, (b"corrupted blob",)); db.commit()
                    self.assert_code("store_corrupt", fn, ref)
                finally:
                    db.execute("UPDATE " + table + " SET " + column + "=? WHERE " + where, (old,)); db.commit()


def link_request(run_id="run:r1", record_id="association:l1", **changes):
    return {"record_id": record_id, "run_id": run_id, "roster_id": "roster:r1",
        "association": "exclusive", "task_refs": ["task:t1"], "task_attempt_ref": None,
        "source": dict(SOURCE), "event_time": None, "supersedes": None, **changes}


class LinkSnapshotTest(unittest.TestCase):
    setUp = StoreTest.setUp
    assert_code = StoreTest.assert_code

    def create_capture(self, run_id="run:r1", task_ref="task:t1", attempt_ref=None):
        from pdc_context.store import EvidenceStore
        from pdc_context.trace import TraceStore
        from pdc_context.capture import capture_query
        with EvidenceStore.create(self.evidence, project_id="project:p", checkout_ref="checkout:c", project_root=self.root): pass
        with TraceStore.create(self.trace, evidence_state_dir=self.evidence, project_id="project:p", checkout_ref="checkout:c"): pass
        source = self.root / "source.md"
        source.write_bytes(b"synthetic bounded source\n")
        request = {"schema_version": "pdc.query-capture-request.v0", "run_id": run_id, "project_id": "project:p",
            "checkout_ref": "checkout:c", "project_root": str(self.root), "task_ref": task_ref,
            "task_attempt_ref": attempt_ref, "selections": [{"source_path": "source.md", "start_line": 1,
            "end_line": 1, "expected_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]}
        return capture_query(request, evidence_state_dir=self.evidence, trace_dir=self.trace)

    def export(self, snapshot=None):
        from pdc_context.observation_export import export_roster
        return export_roster(self.store, roster_id="roster:r1", snapshot=snapshot or self.store.snapshot())

    def prepare(self):
        self.store.append_record(task()); self.store.append_record(task("task:t2"))
        self.store.append_record(roster(("task:t1", "task:t2")))

    def test_real_run_snapshot_and_replay_without_current_trace(self):
        self.prepare(); captured = self.create_capture()
        first = self.store.link_run(link_request())
        from pdc_context.observation import canonical_json
        self.assertEqual(canonical_json(first["record"]["payload"]["run_snapshot"]), canonical_json(captured.run.as_dict()))
        self.assertEqual(first["record"]["payload"]["run_snapshot_sha256"], hashlib.sha256(canonical_json(captured.run.as_dict())).hexdigest())
        self.assertEqual(first["record"]["payload"]["body_availability"], "available")
        frozen = self.store.snapshot(); report = self.export(frozen)
        (self.root / "source.md").unlink()
        (self.trace / "trace.sqlite3").rename(self.trace / "historical.sqlite3")
        self.assertEqual(first, self.store.link_run(link_request()))
        self.assertEqual(report, self.export(frozen))
        self.assert_code("trace_unavailable", self.store.link_run, link_request(record_id="association:new"))
        self.assert_code("record_conflict", self.store.link_run, link_request(association="unknown", task_refs=[]))

    def test_association_attribution_attempt_and_binding(self):
        self.prepare(); self.store.append_record(attempt()); self.store.append_record(attempt("attempt:b", "task:t2"))
        self.create_capture(attempt_ref="attempt:a1")
        self.assert_code("record_conflict", self.store.link_run, link_request(task_refs=["task:t2"]))
        self.assert_code("record_conflict", self.store.link_run, link_request())
        self.assert_code("record_conflict", self.store.link_run, link_request(task_attempt_ref="attempt:b"))
        self.store.link_run(link_request(task_attempt_ref="attempt:a1"))
        null_capture = self.create_capture("run:null")
        added = self.store.link_run(link_request("run:null", "association:null", task_attempt_ref="attempt:a1"))
        self.assertIsNone(added["record"]["payload"]["run_snapshot"]["request"]["task_attempt_ref"])
        self.assertEqual(added["record"]["payload"]["annotation_origin"], "caller_declared")
        db = sqlite3.connect(self.trace / "trace.sqlite3"); self.addCleanup(db.close)
        db.execute("UPDATE checkouts SET project_root=?", (str(self.base),)); db.commit()
        self.assert_code("binding_conflict", self.store.link_run, link_request("run:null", "association:bad"))
        db.execute("UPDATE checkouts SET project_root=?", (os.path.normcase(str(self.root)),)); db.commit()
        db.execute("UPDATE config SET project_id='project:other'"); db.commit()
        self.assert_code("binding_conflict", self.store.link_run, link_request("run:null", "association:project"))
        db.execute("UPDATE config SET project_id='project:p'"); db.commit()
        from pdc_context.store import EvidenceStore
        from pdc_context.trace import TraceStore
        from pdc_context.capture import capture_query
        with EvidenceStore.open(self.evidence, project_id="project:p", checkout_ref="checkout:c", read_only=False) as evidence:
            evidence.bind_checkout("checkout:other", self.root)
        with TraceStore.create(self.trace, evidence_state_dir=self.evidence, project_id="project:p", checkout_ref="checkout:other"): pass
        foreign_request = {**null_capture.run.request, "run_id":"run:other-checkout", "checkout_ref":"checkout:other"}
        capture_query(foreign_request, evidence_state_dir=self.evidence, trace_dir=self.trace)
        # The existing public Trace reader refuses a Run outside its checkout.
        self.assert_code("trace_unavailable", self.store.link_run, link_request("run:other-checkout", "association:checkout"))
        self.assert_code("binding_conflict", ObservationStore.open, self.obs, project_id="project:p", checkout_ref="checkout:other")

    def test_shared_unknown_and_generic_forgery(self):
        self.prepare(); self.create_capture()
        self.store.link_run(link_request(record_id="association:shared", association="shared", task_refs=["task:t1", "task:t2"]))
        self.store.link_run(link_request(record_id="association:unknown", association="unknown", task_refs=[]))
        self.assert_code("invalid_record", self.store.append_record, record("run_association", "forged:a", {}))
        self.assert_code("invalid_record", self.store.link_run, {**link_request(), "run_snapshot": {"status": "pack_stored"}})
        report = json.loads(self.export())
        self.assertEqual(len(report["runs"]), 1); self.assertEqual(len(report["tasks"]), 2)
        self.assertEqual(len(report["shared_associations"]), 1); self.assertEqual(len(report["unknown_associations"]), 1)
        self.assertTrue(all(not row["exclusive_associations"] for row in report["tasks"]))

    def test_incomplete_and_body_missing_remain_separate(self):
        from pdc_context.trace import TraceStore, evidence_id_for
        from pdc_context.store import EvidenceStore
        self.prepare(); captured = self.create_capture()
        with TraceStore.open(self.trace, evidence_state_dir=self.evidence, project_id="project:p", checkout_ref="checkout:c", read_only=False) as trace:
            request = {**captured.run.request, "run_id": "run:incomplete"}; trace.begin_run(request)
            first = self.store.link_run(link_request("run:incomplete", "association:incomplete"))
            self.assertEqual(first["record"]["payload"]["run_snapshot"]["status"], "incomplete")
            with EvidenceStore.open(self.evidence, project_id="project:p", checkout_ref="checkout:c", read_only=False) as evidence:
                ref = evidence.put_context_pack(evidence_id_for("run:incomplete"), captured.pack_bytes)
            trace.finish_run("run:incomplete", evidence_ref=ref)
        self.assertEqual(first, self.store.link_run(link_request("run:incomplete", "association:incomplete")))
        second = self.store.link_run(link_request("run:incomplete", "association:completed", supersedes="association:incomplete"))
        self.assertEqual(second["record"]["payload"]["run_snapshot"]["status"], "pack_stored")
        for body in (self.evidence / "bodies").iterdir(): body.write_bytes(b"corrupt")
        missing = self.store.link_run(link_request(record_id="association:missing"))
        self.assertEqual(missing["record"]["payload"]["body_availability"], "unavailable")
        self.assertEqual(missing["record"]["payload"]["run_snapshot"]["status"], "pack_stored")

    def test_snapshot_high_water_cutoff_and_clock_rollback(self):
        self.store.append_record(task()); self.store.append_record(roster())
        before = self.store.snapshot(); first = self.store.read_snapshot_records(before); report = self.export(before)
        with patch("pdc_context.observation_store.utc_now", return_value="2020-01-01T00:00:00.000Z"):
            late = task("task:late"); late["event_time"] = "2010-01-01T00:00:00.000Z"
            self.store.append_record(late); self.store.put_anchor("anchor:late", anchor_metadata(), b"late")
            self.store.append_record(outcome())
        self.assertEqual(self.store.read_snapshot_records(before), first)
        self.assertEqual(self.export(before), report)
        self.assertEqual(self.store.snapshot()["high_water_seq"], before["high_water_seq"] + 3)
        self.assertNotEqual(self.export(), report)

    def test_snapshot_tamper_and_invisible_dependencies(self):
        from pdc_context.observation import digest
        with patch("pdc_context.observation_store.utc_now", return_value="2022-01-01T00:00:00.000Z"):
            self.store.put_anchor("anchor:future", anchor_metadata(), b"later recorded")
        with patch("pdc_context.observation_store.utc_now", return_value="2020-01-01T00:00:00.000Z"):
            self.store.append_record(task(basis_anchor_ids=["anchor:future"])); self.store.append_record(roster())
        before = self.store.snapshot(data_cutoff="2021-01-01T00:00:00.000Z")
        self.assert_code("missing_reference", self.export, before)
        for changes in ({"high_water_seq": True}, {"high_water_seq": 99}, {"store_id": "another"}, {"project_id": "other:p"}):
            forged = {**before, **changes}; forged["snapshot_sha256"] = digest({k:v for k,v in forged.items() if k != "snapshot_sha256"})
            self.assert_code("invalid_snapshot", self.store.read_snapshot_records, forged)
        self.assert_code("invalid_snapshot", self.store.snapshot, data_cutoff="9999-01-01T00:00:00.000Z")
        self.assert_code("invalid_snapshot", self.store.read_snapshot_records, {**before, "snapshot_sha256": "0" * 64})

    def test_anchor_body_damage_does_not_rewrite_old_export(self):
        self.store.put_anchor("anchor:a", anchor_metadata(), b"original")
        self.store.append_record(task(basis_anchor_ids=["anchor:a"])); self.store.append_record(roster())
        snap = self.store.snapshot(); before = self.export(snap)
        db = sqlite3.connect(self.obs / "observation.sqlite3"); self.addCleanup(db.close)
        db.execute("UPDATE anchors SET body=? WHERE item_id=?", (b"damaged", "anchor:a")); db.commit()
        self.assert_code("store_corrupt", self.store.read_anchor, "anchor:a")
        self.assertEqual(self.export(snap), before)

    def test_export_record_budget_and_output_bytes(self):
        self.store.append_record(task()); self.store.append_record(roster())
        for index in range(1023): self.store.append_record(intervention("intervention:" + str(index)))
        self.assert_code("export_too_large", self.export)

    def test_actual_eight_mib_export_budget(self):
        refs = ["anchor:" + str(i) + ":" + "x" * 112 for i in range(64)]
        for ref in refs: self.store.put_anchor(ref, anchor_metadata(), None)
        self.store.append_record(task()); self.store.append_record(roster())
        for number in range(500):
            self.store.append_record(outcome("outcome:large" + str(number), artifact_anchor_ids=refs, basis_anchor_ids=refs))
        self.assert_code("export_too_large", self.export)

    def test_shared_primary_task_missing_run_and_empty_store_snapshot(self):
        empty = self.store.snapshot(); self.assertEqual(empty["high_water_seq"], 0)
        self.assertEqual(self.store.read_snapshot_records(empty), ())
        self.prepare(); self.store.append_record(task("task:t3"))
        self.store.put_anchor("anchor:revision", anchor_metadata(), b"added task basis")
        revision = roster(("task:t1","task:t2","task:t3"), record_id="roster:r2", revision=2, previous_roster_id="roster:r1")
        revision["payload"]["entries"][2]["reason_anchor_ids"] = ["anchor:revision"]
        self.store.append_record(revision)
        self.create_capture()
        self.assert_code("record_conflict", self.store.link_run, link_request(roster_id="roster:r2", association="shared", task_refs=["task:t2","task:t3"]))
        self.assert_code("trace_unavailable", self.store.link_run, link_request(run_id="run:missing"))
        self.assertEqual(self.store.read_snapshot_records(empty), ())

    def test_six_tasks_all_preserved_without_semantic_verdicts(self):
        for name, kind, body in (("basis", "goal", b"prior rule"), ("artifact1", "artifact", b"declared validation: pass"),
                                 ("artifact2", "artifact", b"declared validation: fail"), ("observe", "human_feedback", b"complete observation")):
            self.store.put_anchor("anchor:" + name, anchor_metadata(kind=kind, source={"kind":"human_confirmed","ref":"fixture:review"}), body)
        tasks = ["task:t" + str(i) for i in range(1, 7)]
        for ref in tasks: self.store.append_record(task(ref, applicability="not_applicable" if ref == "task:t6" else "applicable"))
        entries = [{"task_ref": ref, "inclusion": "cancelled" if ref == "task:t5" else "not_applicable" if ref == "task:t6" else "included",
                    "reason_anchor_ids": ["anchor:basis"]} for ref in tasks]
        self.store.append_record(roster(tuple(tasks), entries=entries))
        self.store.append_record(attempt()); self.store.append_record(attempt("attempt:a2", retry_of_attempt_ref="attempt:a1"))
        for number, attempt_ref in ((1,"attempt:a1"),(2,"attempt:a1"),(3,"attempt:a2")):
            self.create_capture("run:t1-" + str(number), attempt_ref=attempt_ref)
            request = link_request("run:t1-" + str(number), "association:t1-" + str(number), task_attempt_ref=attempt_ref)
            self.assertEqual(self.store.link_run(request), self.store.link_run(request))
        self.create_capture("run:t3", "task:t3"); self.store.link_run(link_request("run:t3", "association:t3", task_refs=["task:t3"]))
        self.create_capture("run:t5", "task:t5"); self.store.link_run(link_request("run:t5", "association:t5", task_refs=["task:t5"]))
        self.create_capture("run:shared"); self.store.link_run(link_request("run:shared", "association:shared", association="shared", task_refs=["task:t1","task:t2"]))
        self.create_capture("run:unknown"); self.store.link_run(link_request("run:unknown", "association:unknown", association="unknown", task_refs=[]))
        self.store.append_record(outcome(artifact_anchor_ids=["anchor:artifact1"], basis_anchor_ids=["anchor:observe"]))
        self.store.append_record(outcome("outcome:t2", "task:t2", assertion="failure", artifact_anchor_ids=["anchor:artifact2"], basis_anchor_ids=["anchor:observe"]))
        self.store.append_record(outcome("outcome:t3", "task:t3"))
        self.store.append_record(outcome("outcome:t4", "task:t4", assertion="unknown", maturity="not_due"))
        self.store.append_record(intervention()); self.store.append_record(intervention("intervention:t2", "task:t2", category="project_correction"))
        for ref in tasks[:2]: self.store.append_record(coverage("coverage:"+ref, ref, completeness="complete", basis_anchor_ids=["anchor:observe"]))
        self.store.append_record(coverage("coverage:disabled", "task:t2", domain="capture", completeness="complete", basis_anchor_ids=["anchor:observe"]))
        snapshot = self.store.snapshot(); raw = self.export(snapshot); result = json.loads(raw)
        self.assertEqual(raw, self.export(snapshot)); self.assertTrue(raw.endswith(b'\n'))
        rows = {row["task"]["record"]["record_id"]: row for row in result["tasks"]}
        self.assertEqual(list(rows), tasks); self.assertEqual(len(rows["task:t1"]["attempts"]), 2)
        self.assertEqual(len(rows["task:t1"]["exclusive_associations"]), 3)
        self.assertFalse(rows["task:t2"]["exclusive_associations"])
        self.assertIn("success_without_artifact", rows["task:t3"]["gaps"])
        self.assertIn("intervention_coverage_unknown", rows["task:t3"]["gaps"])
        self.assertEqual(rows["task:t4"]["outcomes"][0]["record"]["payload"]["maturity"], "not_due")
        self.assertEqual(rows["task:t5"]["inclusion"], "cancelled"); self.assertEqual(rows["task:t6"]["inclusion"], "not_applicable")
        self.assertEqual(len(result["runs"]), 7)
        for forbidden in (b'verified_success', b'success_rate', b'RSI', b'correction_count'):
            self.assertNotIn(forbidden, raw)
        self.store.append_record(outcome("outcome:opposes", assertion="failure"))
        self.store.append_record(outcome("outcome:resolution", resolves=["outcome:o1","outcome:opposes"], basis_anchor_ids=["anchor:observe"]))
        new_row = json.loads(self.export())["tasks"][0]
        self.assertEqual(len(new_row["outcomes"]), 3)
        self.assertIn("opposing_outcome_declarations", new_row["gaps"])
        self.assertEqual(raw, self.export(snapshot))


class CoverageWindowTest(unittest.TestCase):
    setUp_store = StoreTest.setUp
    START = "2026-10-01T00:00:00.000Z"
    END = "2026-10-03T00:00:00.000Z"

    def setUp(self):
        self.setUp_store()
        self.store.append_record(task())
        self.store.append_record(roster(window_start=self.START, window_end=self.END))
        self.store.put_anchor("anchor:coverage", anchor_metadata(kind="human_feedback"), b"Caller supplied observation basis")

    def add_coverage(self, ref, *, supersedes=None, **changes):
        value = coverage(ref, window_start=self.START, window_end=self.END,
                         completeness="complete", basis_anchor_ids=["anchor:coverage"])
        value["payload"].update(changes); value["supersedes"] = supersedes
        return self.store.append_record(value)

    def report(self, snapshot=None):
        from pdc_context.observation_export import export_roster
        return export_roster(self.store, roster_id="roster:r1", snapshot=snapshot or self.store.snapshot())

    def row(self):
        return json.loads(self.report())["tasks"][0]

    def assert_unknown(self, row):
        self.assertIn("intervention_coverage_unknown", row["gaps"])
        self.assertEqual(row["interventions"], [])
        self.assertNotIn("correction_count", row)

    def test_same_or_enclosing_window_complete_remains_declaration(self):
        first = self.add_coverage("coverage:full")
        row = self.row()
        self.assertNotIn("intervention_coverage_unknown", row["gaps"])
        self.assertEqual(row["coverage"], [first])
        self.assertEqual(row["coverage"][0]["source_origin"], "caller_declared")
        self.assertNotIn("correction_count", row)
        self.add_coverage("coverage:broad", window_start="2026-09-01T00:00:00.000Z", window_end="2026-11-01T00:00:00.000Z")
        self.assertNotIn("intervention_coverage_unknown", self.row()["gaps"])

    def test_nonintersecting_complete_windows_preserve_unknown(self):
        for number, start, end in ((1,"2020-01-01T00:00:00.000Z","2020-01-02T00:00:00.000Z"),
                                  (2,"2030-01-01T00:00:00.000Z","2030-01-02T00:00:00.000Z")):
            self.add_coverage("coverage:outside" + str(number), window_start=start, window_end=end)
            row = self.row(); self.assert_unknown(row); self.assertEqual(len(row["coverage"]), number)

    def test_only_partial_window_complete_and_adjacent_windows_do_not_fill_gap(self):
        middle = "2026-10-02T00:00:00.000Z"
        first = self.add_coverage("coverage:left", window_end=middle)
        self.assert_unknown(self.row())
        second = self.add_coverage("coverage:right", window_start=middle)
        row = self.row(); self.assert_unknown(row)
        self.assertEqual(row["coverage"], [first, second])
        self.add_coverage("coverage:touch", window_start=self.END, window_end=self.END)
        self.assert_unknown(self.row())

    def test_explicit_partial_revision_retains_history_and_old_snapshot_bytes(self):
        first = self.add_coverage("coverage:full")
        snapshot = self.store.snapshot(); original = self.report(snapshot)
        self.assertNotIn("intervention_coverage_unknown", json.loads(original)["tasks"][0]["gaps"])
        with patch("pdc_context.observation_store.utc_now", return_value="2000-01-01T00:00:00.000Z"):
            revised = self.add_coverage("coverage:partial", supersedes="coverage:full", completeness="partial")
        row = self.row(); self.assert_unknown(row); self.assertEqual(row["coverage"], [first, revised])
        self.assertEqual(self.report(snapshot), original)
        self.assertEqual(self.report(snapshot), original)

    def test_explicit_unknown_revision_preserves_unknown(self):
        first = self.add_coverage("coverage:full")
        revised = self.add_coverage("coverage:unknown", supersedes="coverage:full", completeness="unknown")
        row = self.row(); self.assert_unknown(row); self.assertEqual(row["coverage"], [first, revised])

    def test_explicit_chain_can_restore_complete_without_removing_history(self):
        first = self.add_coverage("coverage:full")
        second = self.add_coverage("coverage:partial", supersedes="coverage:full", completeness="partial")
        self.assert_unknown(self.row())
        third = self.add_coverage("coverage:review", supersedes="coverage:partial")
        row = self.row()
        self.assertNotIn("intervention_coverage_unknown", row["gaps"])
        self.assertEqual(row["coverage"], [first, second, third])
        self.assertTrue(all(item["source_origin"] == "caller_declared" for item in row["coverage"]))

    def test_unlinked_partial_is_not_overruled_by_later_complete(self):
        self.add_coverage("coverage:partial", completeness="partial")
        self.add_coverage("coverage:latest-full")
        self.assert_unknown(self.row())

    def test_unlinked_unknown_overlapping_window_blocks_complete(self):
        self.add_coverage("coverage:full")
        self.add_coverage("coverage:unknown", completeness="unknown", window_start="2026-10-02T00:00:00.000Z")
        self.assert_unknown(self.row())

    def test_explicit_fork_does_not_choose_latest_complete_branch(self):
        self.add_coverage("coverage:original")
        self.add_coverage("coverage:partial-branch", supersedes="coverage:original", completeness="partial")
        self.add_coverage("coverage:complete-branch", supersedes="coverage:original")
        row = self.row(); self.assert_unknown(row); self.assertEqual(len(row["coverage"]), 3)

    def test_unrelated_window_or_domain_partial_does_not_block_complete(self):
        self.add_coverage("coverage:full")
        self.add_coverage("coverage:old-partial", completeness="partial", window_start="2020-01-01T00:00:00.000Z", window_end="2020-01-02T00:00:00.000Z")
        self.add_coverage("coverage:capture", domain="capture", completeness="partial")
        row = self.row(); self.assertEqual(len(row["coverage"]), 3)
        self.assertNotIn("intervention_coverage_unknown", row["gaps"])

    def test_revision_to_other_window_retracts_prior_whole_claim(self):
        self.add_coverage("coverage:full")
        self.add_coverage("coverage:revised-window", supersedes="coverage:full", completeness="partial",
                          window_start="2020-01-01T00:00:00.000Z", window_end="2020-01-02T00:00:00.000Z")
        row = self.row(); self.assert_unknown(row); self.assertEqual(len(row["coverage"]), 2)


if __name__ == "__main__":
    unittest.main()
