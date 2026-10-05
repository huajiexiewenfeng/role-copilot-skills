import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc_context.capture import read_capture
from pdc_context.pack import build_pack
from pdc_context.store import EvidenceStore
from pdc_context.trace import TraceStore
from test_context_store import make_pack, tree
from test_context_trace import request_for

CLI = Path(__file__).resolve().parents[1] / "pdc_query_capture_cli.py"


class ContextCaptureCliTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source, self.state, self.trace_dir = self.base / "source", self.base / "evidence", self.base / "trace"
        self.expected = make_pack(self.source)
        self.request = request_for(self.source)
        with EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source):
            pass
        self.env = os.environ.copy()
        self.env.update({"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})

    def args(self, command, **changes):
        state = changes.get("state", self.state)
        trace_dir = changes.get("trace_dir", self.trace_dir)
        args = [sys.executable, "-B", str(CLI), command, "--evidence-state-dir", str(state), "--trace-dir", str(trace_dir)]
        if command in ("init", "read"):
            args += ["--project-id", "project:one", "--checkout-ref", "checkout:one"]
        if command == "read":
            args += ["--run-id", changes.get("run_id", "run:one")]
        return args

    def invoke(self, command, data=None, **changes):
        return subprocess.run(self.args(command, **changes), input=data, capture_output=True, env=self.env, timeout=20)

    def initialize(self):
        result = self.invoke("init")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")
        receipt = json.loads(result.stderr)
        self.assertEqual(receipt["status"], "trace_initialized")
        self.assertNotIn("evidence_ref", receipt)
        return result

    def test_init_capture_read_have_distinct_stdout_and_single_safe_receipts(self):
        before = tree(self.source)
        self.initialize()
        first = self.invoke("capture", json.dumps(self.request, ensure_ascii=False).encode("utf-8"))
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, self.expected)
        self.assertEqual(first.stderr.count(b"\n"), 1)
        self.assertLessEqual(len(first.stderr), 16384)
        receipt = json.loads(first.stderr)
        self.assertEqual(receipt["schema_version"], "pdc.query-capture-receipt.v0")
        self.assertEqual(receipt["status"], "pack_stored")
        self.assertFalse(receipt["replayed"])
        self.assertEqual(receipt["host_received"], "unknown")
        self.assertEqual(receipt["model_adoption"], "unknown")
        self.assertEqual(receipt["observed_scope"], "selected_source_capture_and_storage")
        self.assertEqual(receipt["timing_scope"], "capture_call_only")
        self.assertEqual(receipt["evidence_ref"]["content_sha256"], hashlib.sha256(first.stdout).hexdigest())
        self.assertEqual(receipt["evidence_ref"]["input_origin"], "caller_supplied")
        self.assertEqual(tree(self.source), before)
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        before = tree(self.base)
        history = self.invoke("read")
        replay = self.invoke("capture", json.dumps(self.request).encode())
        for result in (history, replay):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, first.stdout)
            self.assertTrue(json.loads(result.stderr)["replayed"])
        self.assertEqual(tree(self.base), before)

    def test_disabled_or_missing_command_has_no_capture_writes(self):
        before = tree(self.base)
        result = subprocess.run([sys.executable, "-B", str(CLI)], capture_output=True, env=self.env, timeout=20)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["code"], "invalid_arguments")
        self.assertEqual(tree(self.base), before)

    def test_invalid_utf8_duplicate_keys_nonfinite_json_and_unknown_fields_are_safe(self):
        self.initialize()
        requests = [b"\xff", b"{broken", b'{"run_id":"a","run_id":"b"}', b'{"value":NaN}',
                    json.dumps(dict(self.request, capture_origin="runtime_observed")).encode(),
                    json.dumps(dict(self.request, max_pack_bytes=True)).encode()]
        before = tree(self.base)
        for data in requests:
            with self.subTest(data=data[:40]):
                result = self.invoke("capture", data)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                receipt = json.loads(result.stderr)
                self.assertEqual(receipt["status"], "capture_error")
                self.assertNotIn("PRIVATE", result.stderr.decode())
                self.assertNotIn(str(self.base), result.stderr.decode())
                self.assertLess(len(result.stderr), 1024)
        self.assertEqual(tree(self.base), before)

    def test_oversized_stdin_is_rejected_before_store_access(self):
        before = tree(self.base)
        result = self.invoke("capture", b"x" * (1048576 + 1))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["code"], "request_too_large")
        self.assertEqual(tree(self.base), before)

    def test_missing_trace_or_evidence_is_not_implicitly_created(self):
        before = tree(self.base)
        result = self.invoke("capture", json.dumps(self.request).encode())
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["code"], "trace_missing")
        result = self.invoke("init", state=self.base / "missing-evidence")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["code"], "store_missing")
        self.assertEqual(tree(self.base), before)

    def test_storage_and_capture_failure_keep_stdout_empty(self):
        self.initialize()
        (self.source / "rules.md").write_bytes(b"changed")
        result = self.invoke("capture", json.dumps(self.request).encode())
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["code"], "source_changed")
        with TraceStore.open(self.trace_dir, evidence_state_dir=self.state, project_id="project:one", checkout_ref="checkout:one") as trace:
            self.assertEqual(trace.get_run("run:one").status, "capture_failed")

    def test_broken_stdout_is_nonzero_without_erasing_stored_terminal(self):
        source = self.base / "large-source"
        source.mkdir()
        (source / "rules.md").write_bytes(b"large" * 40000)
        request = request_for(source, max_pack_bytes=524288)
        expected = build_pack(source, project_id="project:one", task_ref="task:one",
                              selections=request["selections"], max_pack_bytes=524288)
        state, trace_dir = self.base / "large-evidence", self.base / "large-trace"
        with EvidenceStore.create(state, project_id="project:one", checkout_ref="checkout:one", project_root=source, max_evidence_bytes=524288):
            pass
        result = self.invoke("init", state=state, trace_dir=trace_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        process = subprocess.Popen(self.args("capture", state=state, trace_dir=trace_dir), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        process.stdout.close()
        process.stdout = None
        try:
            _, stderr = process.communicate(json.dumps(request).encode(), timeout=20)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(json.loads(stderr)["code"], "output_unavailable")
        result = read_capture("run:one", evidence_state_dir=state, trace_dir=trace_dir, project_id="project:one", checkout_ref="checkout:one")
        self.assertEqual(result.run.status, "pack_stored")
        self.assertEqual(result.run.host_received, "unknown")
        self.assertEqual(json.loads(result.pack_bytes)["payload"]["entries"], json.loads(expected)["payload"]["entries"])

    def test_broken_stderr_is_nonzero_and_success_stdout_is_not_host_receipt(self):
        self.initialize()
        process = subprocess.Popen(self.args("capture"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=self.env)
        process.stderr.close()
        process.stderr = None
        try:
            stdout, _ = process.communicate(json.dumps(self.request).encode(), timeout=20)
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(stdout, self.expected)
        result = read_capture("run:one", evidence_state_dir=self.state, trace_dir=self.trace_dir,
                              project_id="project:one", checkout_ref="checkout:one")
        self.assertEqual(result.run.host_received, "unknown")
