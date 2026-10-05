import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc_context.pack import build_pack, canonical_json
from pdc_context.store import EvidenceStore
from pdc_context.trace import TraceError, TraceStore, validate_request
import pdc_context.trace as trace_module
from test_context_store import make_pack, tree


def request_for(root, run_id="run:one", **changes):
    raw = (root / "rules.md").read_bytes()
    request = {
        "schema_version": "pdc.query-capture-request.v0", "run_id": run_id,
        "project_id": "project:one", "checkout_ref": "checkout:one", "task_ref": "task:one",
        "project_root": str(root.resolve()),
        "selections": [{"source_path": "rules.md", "start_line": 1,
                        "end_line": len(raw.splitlines()), "expected_sha256": hashlib.sha256(raw).hexdigest()}] * 2,
    }
    request.update(changes)
    return request


class ContextTraceTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "source"
        self.state = self.base / "evidence"
        self.trace_dir = self.base / "trace"
        self.emitted = make_pack(self.source)
        self.request = request_for(self.source)
        with EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source):
            pass

    def create(self, **changes):
        options = {"evidence_state_dir": self.state, "project_id": "project:one", "checkout_ref": "checkout:one"}
        options.update(changes)
        store = TraceStore.create(self.trace_dir, **options)
        self.addCleanup(store.close)
        return store

    def open(self, **changes):
        options = {"evidence_state_dir": self.state, "project_id": "project:one", "checkout_ref": "checkout:one"}
        options.update(changes)
        store = TraceStore.open(self.trace_dir, **options)
        self.addCleanup(store.close)
        return store

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(TraceError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_pure_request_defaults_digest_and_order(self):
        normalized = validate_request(self.request)
        self.assertIsNone(normalized["task_attempt_ref"])
        self.assertIsNone(normalized["retry_of_run_id"])
        self.assertEqual(normalized["versions"], {})
        self.assertEqual(normalized["max_source_bytes"], 1048576)
        self.assertEqual(normalized["max_pack_bytes"], 65536)
        self.assertEqual(normalized["selections"], self.request["selections"])
        self.assertEqual(validate_request(normalized), normalized)
        self.assertNotIn("max_source_bytes", self.request)

    def test_request_types_fields_origins_ids_and_budgets_rejected_without_io(self):
        cases = [(None, "invalid_request"), ([], "invalid_request")]
        for key in ("origin", "pack_bytes", "success", "capture_origin"):
            cases.append((dict(self.request, **{key: "runtime_observed"}), "invalid_request"))
        for key in ("run_id", "project_id", "checkout_ref", "task_ref", "task_attempt_ref", "retry_of_run_id"):
            for value in (True, "../invalid", "", "x" * 129):
                cases.append((dict(self.request, **{key: value}), "invalid_id"))
        for key in ("max_source_bytes", "max_pack_bytes"):
            for value in (True, 0, -1, 1.5, sys.maxsize, 2 ** 100):
                cases.append((dict(self.request, **{key: value}), "invalid_budget"))
        before = tree(self.base)
        with patch.object(Path, "resolve", side_effect=AssertionError("pure validation accessed filesystem")):
            for request, code in cases:
                with self.subTest(request=request, code=code):
                    self.error(code, validate_request, request)
        self.assertEqual(tree(self.base), before)

    def test_selections_versions_and_metadata_are_bounded(self):
        for value in ({"unknown": "1"}, {"model": True}, {"model": "secret\ntext"}):
            self.error("invalid_request", validate_request, dict(self.request, versions=value))
        for selection in (dict(self.request["selections"][0], start_line=True),
                          dict(self.request["selections"][0], source_path="../escape"),
                          dict(self.request["selections"][0], expected_sha256="BAD")):
            self.error("invalid_request", validate_request, dict(self.request, selections=[selection]))
        self.error("invalid_request", validate_request, dict(self.request, selections=self.request["selections"] * 33))
        selection = dict(self.request["selections"][0], source_path="x" * 5000)
        self.error("metadata_too_large", validate_request, dict(self.request, selections=[selection] * 4))

    def test_create_open_and_close_keep_evidence_and_source_unchanged(self):
        before_state, before_source = tree(self.state), tree(self.source)
        store = self.create()
        self.assertEqual(store.binding.project_id, "project:one")
        store.close()
        store.close()
        with self.open() as history:
            self.error("run_missing", history.get_run, "run:one")
        with EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source):
            pass
        self.assertEqual(tree(self.state), before_state)
        self.assertEqual(tree(self.source), before_source)
        self.assertEqual(set(tree(self.trace_dir)), {"trace.sqlite3"})

    def test_metadata_budget_remains_bounded_when_capture_duration_grows(self):
        # Find the largest accepted selection without accessing its source.
        low, high, accepted = 1, 16384, None
        before = tree(self.base)
        with patch.object(Path, "resolve", side_effect=AssertionError("validation accessed source")):
            while low <= high:
                size = (low + high) // 2
                request = dict(self.request, selections=[dict(self.request["selections"][0], source_path="x" * size)])
                try:
                    accepted = validate_request(request)
                    low = size + 1
                except TraceError as error:
                    self.assertEqual(error.code, "metadata_too_large")
                    high = size - 1
        self.assertIsNotNone(accepted)
        raw = canonical_json(accepted)
        ref = trace_module.EvidenceRef(accepted["project_id"], accepted["checkout_ref"],
                                      trace_module.evidence_id_for(accepted["run_id"]), accepted["task_ref"],
                                      "f" * 64, accepted["max_pack_bytes"], "f" * 64)
        events = (trace_module._event(accepted["run_id"], 1, "capture_started", "0001-01-01T00:00:00.000Z"),
                  trace_module._event(accepted["run_id"], 2, "pack_stored", "9999-12-31T23:59:59.999Z"))
        future = trace_module.ContextRun(raw.decode(), hashlib.sha256(raw).hexdigest(), events, ref)
        self.assertLessEqual(len(canonical_json(future.as_dict())), 16384)
        self.assertEqual(tree(self.base), before)

    def test_begin_idempotence_conflict_and_fixed_events(self):
        store = self.create()
        self.assertTrue(store.begin_run(self.request))
        before = tree(self.trace_dir)
        self.assertFalse(store.begin_run(validate_request(self.request)))
        self.assertEqual(tree(self.trace_dir), before)
        self.error("run_conflict", store.begin_run, dict(self.request, task_ref="other"))
        run = store.get_run("run:one")
        self.assertEqual(run.status, "incomplete")
        self.assertEqual(run.operation, "query_pack_capture")
        self.assertEqual(run.observed_scope, "selected_source_capture_and_storage")
        self.assertEqual(run.host_received, "unknown")
        self.assertEqual(run.request_sha256, hashlib.sha256(canonical_json(validate_request(self.request))).hexdigest())
        self.assertEqual([(e.seq, e.kind) for e in run.events], [(1, "capture_started")])
        self.assertEqual(run.events[0].producer, "pdc.query-capture")
        self.assertLessEqual(len(canonical_json(run.as_dict())), 16384)

    def test_failure_terminal_is_immutable_and_idempotent(self):
        store = self.create()
        store.begin_run(self.request)
        store.finish_run("run:one", error_code="source_changed")
        run = store.get_run("run:one")
        self.assertEqual(run.status, "capture_failed")
        self.assertEqual(run.error_code, "source_changed")
        self.assertIsNone(run.evidence_ref)
        self.assertEqual([e.seq for e in run.events], [1, 2])
        before = tree(self.trace_dir)
        store.finish_run("run:one", error_code="source_changed")
        self.assertEqual(tree(self.trace_dir), before)
        self.error("run_conflict", store.finish_run, "run:one", error_code="source_unavailable")
        self.error("invalid_terminal", store.finish_run, "run:one", error_code="private message with spaces")

    def test_stored_terminal_verifies_existing_evidence(self):
        store = self.create()
        store.begin_run(self.request)
        evidence_id = "capture:" + hashlib.sha256(b"run:one").hexdigest()
        with EvidenceStore.open(self.state, project_id="project:one", checkout_ref="checkout:one", read_only=False) as evidence:
            ref = evidence.put_context_pack(evidence_id, self.emitted)
        store.finish_run("run:one", evidence_ref=ref)
        run = store.get_run("run:one")
        self.assertEqual(run.status, "pack_stored")
        self.assertEqual(run.evidence_ref, ref)
        self.assertEqual(run.evidence_ref.input_origin, "caller_supplied")
        self.assertEqual(run.events[1].kind, "pack_stored")
        self.error("invalid_terminal", store.finish_run, "run:one", evidence_ref=ref, error_code="source_changed")

    def test_missing_trace_open_and_missing_evidence_create_do_not_initialize(self):
        before = tree(self.base)
        self.error("trace_missing", self.open)
        self.error("trace_missing", self.open, read_only=False)
        self.error("store_missing", self.create, evidence_state_dir=self.base / "missing")
        self.assertEqual(tree(self.base), before)

    def test_strict_boolean_and_ids_fail_before_path_access(self):
        before = tree(self.base)
        for value in (None, 0, 0.0, "", [], {}, 1, "false"):
            with self.subTest(value=value), patch.object(Path, "resolve", side_effect=AssertionError("unexpected IO")):
                self.error("invalid_read_only", self.open, read_only=value)
        self.error("invalid_id", self.create, project_id="../wrong")
        self.assertEqual(tree(self.base), before)

    def test_default_read_only_rejects_begin_and_finish(self):
        store = self.create()
        store.begin_run(self.request)
        store.close()
        before = tree(self.base)
        with self.open() as history:
            self.error("trace_read_only", history.begin_run, self.request)
            self.error("trace_read_only", history.finish_run, "run:one", error_code="source_changed")
        self.assertEqual(tree(self.base), before)

    def test_wrong_bindings_and_containing_directories_are_rejected(self):
        self.error("binding_conflict", self.create, project_id="other")
        self.error("binding_conflict", self.create, checkout_ref="other")
        for trace_dir in (self.source, self.source / "trace", self.base):
            self.error("trace_in_project", TraceStore.create, trace_dir, evidence_state_dir=self.state,
                       project_id="project:one", checkout_ref="checkout:one")
        self.error("trace_in_evidence", TraceStore.create, self.state / "trace", evidence_state_dir=self.state,
                   project_id="project:one", checkout_ref="checkout:one")
        self.create()
        other = self.base / "other-evidence"
        with EvidenceStore.create(other, project_id="project:one", checkout_ref="checkout:one", project_root=self.source):
            pass
        self.error("binding_conflict", self.open, evidence_state_dir=other)

    def test_non_trace_directory_is_never_overwritten(self):
        self.trace_dir.mkdir()
        (self.trace_dir / "foreign").write_bytes(b"keep")
        before = tree(self.base)
        self.error("invalid_trace_dir", self.create)
        self.assertEqual(tree(self.base), before)

    def test_unknown_schema_and_corrupt_sqlite_fail_closed(self):
        self.create().close()
        database = self.trace_dir / "trace.sqlite3"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("PRAGMA user_version=900")
        before = tree(self.base)
        self.error("unsupported_schema", self.open)
        self.assertEqual(tree(self.base), before)
        database.write_bytes(b"broken sqlite")
        before = tree(self.base)
        self.error("trace_corrupt", self.open)
        self.assertEqual(tree(self.base), before)

    def test_history_does_not_require_source_directory(self):
        store = self.create()
        store.begin_run(self.request)
        store.finish_run("run:one", error_code="source_changed")
        store.close()
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        with self.open() as history:
            self.assertEqual(history.get_run("run:one").status, "capture_failed")

    def test_lock_wait_and_failed_begin_have_no_partial_event(self):
        store = self.create()
        with closing(sqlite3.connect(self.trace_dir / "trace.sqlite3")) as lock:
            lock.execute("BEGIN IMMEDIATE")
            started = time.monotonic()
            self.error("trace_busy", store.begin_run, self.request)
            self.assertLess(time.monotonic() - started, 3)
            lock.rollback()
        self.error("run_missing", store.get_run, "run:one")
        with patch.object(trace_module, "_commit", side_effect=OSError("private path")):
            self.error("trace_unavailable", store.begin_run, self.request)
        self.error("run_missing", store.get_run, "run:one")
        self.assertTrue(store.begin_run(self.request))

    def test_two_processes_have_one_begin_winner(self):
        self.create().close()
        child = '''import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from pdc_context.trace import TraceStore
with TraceStore.open(Path(sys.argv[2]),evidence_state_dir=Path(sys.argv[3]),project_id="project:one",checkout_ref="checkout:one",read_only=False) as store:
 print(json.dumps({"began":store.begin_run(json.loads(sys.argv[4]))}))
'''
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        args = [sys.executable, "-B", "-c", child, str(Path(__file__).resolve().parents[1]),
                str(self.trace_dir), str(self.state), json.dumps(self.request)]
        processes = [subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) for _ in range(2)]
        results = []
        try:
            for process in processes:
                stdout, stderr = process.communicate(timeout=20)
                self.assertEqual(process.returncode, 0, stderr.decode("utf-8"))
                results.append(json.loads(stdout))
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        self.assertEqual(sorted(r["began"] for r in results), [False, True])
        self.assertEqual(len(self.open().get_run("run:one").events), 1)
        print("trace begin process results: " + json.dumps(results))
