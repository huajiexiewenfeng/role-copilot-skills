import base64
import dataclasses
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc_context.pack import PackError, build_pack
from pdc_context.records import EvidenceError
from pdc_context.store import EvidenceStore
from pdc_context.trace import TraceError, TraceStore
from pdc_context.capture import CaptureRequest, capture_query, read_capture
import pdc_context.capture as capture_module
import pdc_context.trace as trace_module
from test_context_store import make_pack, tree
from test_context_trace import request_for


class ContextCaptureTest(unittest.TestCase):
    def test_read_invalid_run_id_is_rejected_before_store_access(self):
        with patch.object(TraceStore, "open", side_effect=AssertionError("invalid ID accessed storage")):
            for run_id in (True, 1, None, "../invalid", "", "x" * 129):
                with self.subTest(run_id=run_id):
                    with self.assertRaises(TraceError) as caught:
                        read_capture(run_id, evidence_state_dir=self.state, trace_dir=self.trace_dir,
                                     project_id="project:one", checkout_ref="checkout:one")
                    self.assertEqual(caught.exception.code, "invalid_id")

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source, self.state, self.trace_dir = self.base / "source", self.base / "evidence", self.base / "trace"
        self.expected = make_pack(self.source)
        self.request = request_for(self.source)
        with EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source):
            pass
        with TraceStore.create(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one"):
            pass

    def capture(self, request=None):
        return capture_query(self.request if request is None else request, evidence_state_dir=self.state, trace_dir=self.trace_dir)

    def read(self, run_id="run:one"):
        return read_capture(run_id, evidence_state_dir=self.state, trace_dir=self.trace_dir,
                            project_id="project:one", checkout_ref="checkout:one")

    def stored_run(self):
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            return trace.get_run("run:one")

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(TraceError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_real_source_s0_store_trace_and_return_bytes_are_identical(self):
        before = tree(self.source)
        request = CaptureRequest.from_mapping(self.request)
        with patch.object(capture_module, "build_pack", wraps=build_pack) as actual_capture:
            first = self.capture(request)
        self.assertEqual(actual_capture.call_count, 1)
        self.assertEqual(first.pack_bytes, self.expected)
        self.assertEqual(first.evidence_ref.content_sha256, hashlib.sha256(self.expected).hexdigest())
        self.assertFalse(first.replayed)
        self.assertEqual(first.evidence_ref.input_origin, "caller_supplied")
        self.assertEqual(first.evidence_ref.observed_scope, "stored_pack_bytes_only")
        self.assertEqual(first.run.status, "pack_stored")
        self.assertEqual(first.run.operation, "query_pack_capture")
        self.assertEqual(first.run.observed_scope, "selected_source_capture_and_storage")
        self.assertEqual(first.run.host_received, "unknown")
        self.assertEqual([event.kind for event in first.run.events], ["capture_started", "pack_stored"])
        self.assertEqual(tree(self.source), before)
        self.assertEqual(self.read().pack_bytes, first.pack_bytes)

    def test_completed_request_replays_without_reading_current_sources(self):
        first = self.capture()
        (self.source / "rules.md").write_bytes(b"changed source")
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        before = tree(self.base)
        with patch.object(capture_module, "build_pack", side_effect=AssertionError("history recaptured")):
            again = self.capture()
            history = self.read()
        self.assertEqual(again.pack_bytes, first.pack_bytes)
        self.assertEqual(history.pack_bytes, first.pack_bytes)
        self.assertTrue(again.replayed)
        self.assertTrue(history.replayed)
        self.assertEqual(tree(self.base), before)

    def test_same_id_other_request_conflicts_without_capture(self):
        self.capture()
        before = tree(self.base)
        with patch.object(capture_module, "build_pack", side_effect=AssertionError("conflict captured")):
            self.error("run_conflict", self.capture, dict(self.request, task_ref="other"))
        self.assertEqual(tree(self.base), before)

    def test_failed_request_keeps_original_failure_after_source_is_restored(self):
        raw = (self.source / "rules.md").read_bytes()
        (self.source / "rules.md").write_bytes(b"new bytes")
        self.error("source_changed", self.capture)
        self.assertEqual(self.stored_run().status, "capture_failed")
        (self.source / "rules.md").write_bytes(raw)
        before = tree(self.base)
        with patch.object(capture_module, "build_pack", side_effect=AssertionError("failed run recaptured")):
            self.error("source_changed", self.capture)
            self.error("source_changed", self.read)
        self.assertEqual(tree(self.base), before)

    def test_incomplete_request_is_never_stolen_or_repaired(self):
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one", read_only=False) as trace:
            trace.begin_run(self.request)
        before = tree(self.base)
        with patch.object(capture_module, "build_pack", side_effect=AssertionError("incomplete run recaptured")):
            self.error("run_incomplete", self.capture)
            self.error("run_incomplete", self.read)
        self.assertEqual(tree(self.base), before)

    def test_same_task_multiple_runs_attempt_and_explicit_retry_remain_declarations(self):
        first = self.capture()
        second = self.capture(dict(self.request, run_id="run:two", retry_of_run_id="run:one"))
        third = self.capture(dict(self.request, run_id="run:three", task_attempt_ref="attempt:two", versions={"model": "unknown"}))
        self.assertEqual(first.run.request["task_ref"], second.run.request["task_ref"])
        self.assertIsNone(second.run.request["task_attempt_ref"])
        self.assertEqual(second.run.request["retry_of_run_id"], "run:one")
        self.assertEqual(third.run.request["task_attempt_ref"], "attempt:two")
        self.assertEqual(third.run.versions_origin, "caller_declared")
        self.assertNotEqual(first.evidence_ref.evidence_id, second.evidence_ref.evidence_id)

    def test_bad_input_and_forged_origin_are_rejected_before_storage_access(self):
        before = tree(self.base)
        with patch.object(EvidenceStore, "open", side_effect=AssertionError("bad input accessed storage")):
            for key in ("pack_bytes", "capture_origin", "success", "observed_scope"):
                self.error("invalid_request", self.capture, dict(self.request, **{key: "runtime_observed"}))
            self.error("invalid_budget", self.capture, dict(self.request, max_pack_bytes=True))
        self.assertEqual(tree(self.base), before)

    def test_new_capture_requires_current_bound_root_and_existing_stores(self):
        before = tree(self.base)
        self.error("binding_conflict", self.capture, dict(self.request, project_root=str(self.base)))
        missing = self.base / "missing-trace"
        self.error("trace_missing", capture_query, self.request, evidence_state_dir=self.state, trace_dir=missing)
        self.assertEqual(tree(self.base), before)
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        self.error("source_unavailable", self.capture)
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            self.error("run_missing", trace.get_run, "run:one")

    def test_failure_before_start_records_no_run(self):
        before = tree(self.base)
        with patch.object(TraceStore, "begin_run", side_effect=TraceError("trace_busy")):
            self.error("trace_busy", self.capture)
        self.assertEqual(tree(self.base), before)
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            self.error("run_missing", trace.get_run, "run:one")

    def test_capture_and_evidence_errors_record_safe_failed_terminal(self):
        with patch.object(capture_module, "build_pack", side_effect=PackError("source_unavailable")):
            self.error("source_unavailable", self.capture)
        self.assertEqual(self.stored_run().error_code, "source_unavailable")
        request = dict(self.request, run_id="run:evidence-failure")
        with patch.object(EvidenceStore, "put_context_pack", side_effect=EvidenceError("store_unavailable")):
            self.error("store_unavailable", self.capture, request)
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            self.assertEqual(trace.get_run(request["run_id"]).error_code, "store_unavailable")

    def test_unexpected_capture_error_is_safe_and_terminal_failure_can_remain_incomplete(self):
        with patch.object(capture_module, "build_pack", side_effect=RuntimeError("PRIVATE text and path")):
            self.error("capture_unavailable", self.capture)
        self.assertEqual(self.stored_run().error_code, "capture_unavailable")
        request = dict(self.request, run_id="run:terminal-failure")
        with patch.object(capture_module, "build_pack", side_effect=PackError("source_changed")), patch.object(TraceStore, "finish_run", side_effect=TraceError("trace_unavailable")):
            self.error("source_changed", self.capture, request)
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            self.assertEqual(trace.get_run(request["run_id"]).status, "incomplete")

    def test_evidence_saved_before_terminal_failure_remains_incomplete(self):
        with patch.object(TraceStore, "finish_run", side_effect=TraceError("trace_unavailable")):
            self.error("trace_unavailable", self.capture)
        self.assertEqual(self.stored_run().status, "incomplete")
        self.assertEqual(len(list((self.state / "bodies").glob("*.pack"))), 1)
        before = tree(self.base)
        self.error("run_incomplete", self.capture)
        self.assertEqual(tree(self.base), before)

    def test_exception_after_real_terminal_commit_is_replayed_from_persistent_record(self):
        commit = trace_module._commit
        calls = 0
        def committed_then_lost(connection):
            nonlocal calls
            calls += 1
            commit(connection)
            if calls == 2:
                raise OSError("PRIVATE commit response failure")
        with patch.object(trace_module, "_commit", side_effect=committed_then_lost):
            self.error("trace_unavailable", self.capture)
        self.assertEqual(self.stored_run().status, "pack_stored")
        again = self.capture()
        self.assertTrue(again.replayed)
        self.assertEqual(again.pack_bytes, self.expected)

    def test_missing_or_corrupt_evidence_never_recaptures_or_overwrites(self):
        first = self.capture()
        body = self.state / "bodies" / (first.evidence_ref.content_sha256 + ".pack")
        original = body.read_bytes()
        body.write_bytes(b"corrupt")
        before = tree(self.base)
        with patch.object(capture_module, "build_pack", side_effect=AssertionError("corruption recaptured")):
            self.error("evidence_corrupt", self.capture)
            self.error("evidence_corrupt", self.read)
        self.assertEqual(tree(self.base), before)
        body.unlink()
        self.error("evidence_missing", self.read)
        self.assertFalse(body.exists())
        self.assertEqual(original, self.expected)

    def test_two_processes_only_one_executes_s0_then_history_replays(self):
        self._two_processes_capture("completed")

    def test_two_processes_inflight_loser_does_not_capture(self):
        self._two_processes_capture("inflight")

    def _two_processes_capture(self, schedule):
        before_source = tree(self.source)
        counter = self.base / "capture-calls.txt"
        gate = self.base / "go"
        child = '''import base64,dataclasses,json,os,sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from pdc_context.capture import capture_query
from pdc_context.trace import TraceError
import pdc_context.capture as capture
original=capture.build_pack
def wait_for(path):
 deadline=time.monotonic()+15
 while not path.exists():
  if time.monotonic()>=deadline:raise TimeoutError("capture test handshake timed out")
  time.sleep(0.01)
def counted(*args,**kwargs):
 fd=os.open(sys.argv[5],os.O_CREAT|os.O_APPEND|os.O_WRONLY|getattr(os,"O_BINARY",0),0o600)
 try:os.write(fd,b"capture\\n")
 finally:os.close(fd)
 Path(sys.argv[6]+".capturing").write_bytes(b"started")
 if sys.argv[7]=="inflight":wait_for(Path(sys.argv[6]+".release"))
 return original(*args,**kwargs)
capture.build_pack=counted
Path(sys.argv[6]+".ready"+sys.argv[8]).write_bytes(b"ready")
wait_for(Path(sys.argv[6]+".go"+sys.argv[8]))
try:
 result=capture_query(json.loads(sys.argv[4]),evidence_state_dir=Path(sys.argv[2]),trace_dir=Path(sys.argv[3]))
 print(json.dumps({"status":"pack_stored","replayed":result.replayed,
 "pack_base64":base64.b64encode(result.pack_bytes).decode("ascii"),"ref":dataclasses.asdict(result.evidence_ref)}))
except TraceError as error:print(json.dumps({"code":error.code}))
'''
        args = [sys.executable, "-B", "-c", child, str(Path(__file__).resolve().parents[1]),
                str(self.state), str(self.trace_dir), json.dumps(self.request), str(counter), str(gate), schedule]
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        processes, results = [], [None, None]

        def wait_for(path):
            deadline = time.monotonic() + 15
            while not path.exists():
                if time.monotonic() >= deadline:
                    self.fail("capture children did not reach handshake: " + path.name)
                time.sleep(0.01)

        def collect(index):
            process = processes[index]
            stdout, stderr = process.communicate(timeout=20)
            self.assertEqual(process.returncode, 0, stderr.decode("utf-8"))
            results[index] = json.loads(stdout)

        try:
            for index in range(2):
                processes.append(subprocess.Popen(args + [str(index)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env))
            for index in range(2):
                wait_for(Path(str(gate) + ".ready" + str(index)))
            Path(str(gate) + ".go0").write_bytes(b"go")
            wait_for(Path(str(gate) + ".capturing"))
            if schedule == "inflight":
                # The winner is blocked inside actual build_pack after Run start.
                self.assertIsNone(processes[0].poll())
                self.assertEqual(self.stored_run().status, "incomplete")
                self.assertEqual(counter.read_bytes(), b"capture\n")
                Path(str(gate) + ".go1").write_bytes(b"go")
                collect(1)
                self.assertEqual(results[1], {"code": "run_incomplete"})
                self.assertIsNone(processes[0].poll())
                self.assertEqual([(e.seq, e.kind) for e in self.stored_run().events], [(1, "capture_started")])
                Path(str(gate) + ".release").write_bytes(b"go")
                collect(0)
            else:
                # Both children exist, but release the loser only after exit.
                collect(0)
                self.assertEqual(self.stored_run().status, "pack_stored")
                Path(str(gate) + ".go1").write_bytes(b"go")
                collect(1)
                self.assertEqual(results[1]["status"], "pack_stored")
                self.assertTrue(results[1]["replayed"])
                self.assertEqual(base64.b64decode(results[1]["pack_base64"], validate=True), self.expected)
                self.assertEqual(results[1]["ref"], results[0]["ref"])
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=5)
        self.assertEqual(counter.read_bytes(), b"capture\n")
        self.assertEqual(results[0]["status"], "pack_stored")
        self.assertFalse(results[0]["replayed"])
        self.assertEqual(base64.b64decode(results[0]["pack_base64"], validate=True), self.expected)
        self.assertEqual(results[0]["ref"]["content_sha256"], hashlib.sha256(self.expected).hexdigest())
        self.assertEqual(results[0]["ref"]["content_bytes"], len(self.expected))
        history = self.capture()
        self.assertTrue(history.replayed)
        self.assertEqual(history.pack_bytes, self.expected)
        self.assertEqual(self.read().pack_bytes, self.expected)
        run = self.stored_run()
        self.assertEqual(len(run.events), 2)
        self.assertEqual([(e.seq, e.kind) for e in run.events], [(1, "capture_started"), (2, "pack_stored")])
        self.assertEqual(len({e.event_id for e in run.events}), 2)
        self.assertEqual(dataclasses.asdict(run.evidence_ref), results[0]["ref"])
        self.assertEqual(counter.read_bytes(), b"capture\n")
        self.assertEqual(tree(self.source), before_source)
        print("capture process results: " + json.dumps({"schedule": schedule, "children": [
            {key: item[key] for key in ("status", "replayed", "code") if key in item} for item in results],
            "actual_capture_count": 1, "body_sha256": hashlib.sha256(history.pack_bytes).hexdigest(),
            "events": [(e.seq, e.kind) for e in run.events]}))
