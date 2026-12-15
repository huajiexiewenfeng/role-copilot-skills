import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from pdc_context.observation import canonical_json
from pdc_context.observation_store import ObservationStore
from pdc_context.store import EvidenceStore
from test_context_observation import (anchor_metadata, coverage, intervention, link_request,
                                     outcome, roster, task)

CLI = SCRIPTS / "pdc_observation_cli.py"


def fingerprints(folder):
    return {str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(folder.rglob("*")) if path.is_file()}


class ObservationCLITest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        # Match the canonical checkout binding even when Windows TEMP uses an 8.3 alias.
        self.base = Path(self.temp.name).resolve(strict=True)
        self.root = self.base / "project"
        self.root.mkdir()
        self.obs = self.base / "obs"; self.evidence = self.base / "evidence"; self.trace = self.base / "trace"
        self.calls = []

    def command(self, action, *extra):
        return [sys.executable, "-B", str(CLI), action, "--observation-dir", str(self.obs),
                "--project-id", "project:p", "--checkout-ref", "checkout:c", *map(str, extra)]

    def call(self, action, value=None, raw=None, extra=()):
        data = raw if raw is not None else b"" if value is None else canonical_json(value)
        command = self.command(action, *extra)
        result = subprocess.run(command, input=data, capture_output=True, cwd=self.root, timeout=20)
        self.calls.append({"command": command, "cwd": str(self.root), "stdin_base64": base64.b64encode(data).decode(),
            "exit_code": result.returncode, "stdout_base64": base64.b64encode(result.stdout).decode(),
            "stderr_base64": base64.b64encode(result.stderr).decode()})
        return result

    def init(self):
        result = self.call("init", extra=("--project-root", self.root, "--evidence-state-dir", self.evidence, "--trace-dir", self.trace))
        self.assert_ok(result, "init")
        return result

    def assert_ok(self, result, action):
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout); self.assertEqual(result.stdout, canonical_json(output) + b"\n")
        receipt = json.loads(result.stderr)
        self.assertEqual(set(receipt), {"schema_version", "action", "status", "output_sha256"})
        self.assertEqual(receipt["schema_version"], "pdc.observation-receipt.v0")
        self.assertEqual(receipt["action"], action); self.assertEqual(receipt["status"], "ok")
        self.assertEqual(receipt["output_sha256"], hashlib.sha256(result.stdout).hexdigest())
        self.assertLessEqual(len(result.stderr), 1024)
        return output

    def assert_error(self, result, code=None):
        self.assertEqual(result.returncode, 2, result.stderr); self.assertEqual(result.stdout, b"")
        receipt = json.loads(result.stderr); self.assertEqual(receipt["status"], "error")
        self.assertNotIn(b"Traceback", result.stderr); self.assertLessEqual(len(result.stderr), 1024)
        if code: self.assertEqual(receipt["code"], code)

    def test_import_help_and_no_opt_in_have_no_state(self):
        before = fingerprints(self.base)
        result = subprocess.run([sys.executable, "-B", "-c", "import sys;sys.path.insert(0,sys.argv[1]);import pdc_observation_cli", str(SCRIPTS)],
                                cwd=self.root, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr); self.assertEqual(result.stdout, b"")
        result = subprocess.run([sys.executable, "-B", str(CLI), "--help"], cwd=self.root, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(fingerprints(self.base), before)

    def test_init_outputs_binding_digest_and_creates_only_observation(self):
        output = json.loads(self.init().stdout)
        self.assertEqual(output["schema_version"], "pdc.observation-init.v0")
        self.assertEqual(len(output["binding_sha256"]), 64)
        self.assertFalse(self.trace.exists()); self.assertFalse(self.evidence.exists()); self.assertEqual(list(self.root.iterdir()), [])

    def test_append_replay_conflict_and_safe_receipt(self):
        self.init(); value = task(goal_text="private body marker")
        first = self.call("append", value); self.assert_ok(first, "append")
        replay = self.call("append", value); self.assertEqual(first.stdout, replay.stdout)
        self.assertNotIn(b"private body marker", first.stderr)
        before = fingerprints(self.obs)
        self.assert_error(self.call("append", task(goal_text="changed")), "record_conflict")
        self.assertEqual(fingerprints(self.obs), before)

    def test_bad_arguments_and_json_never_create_state(self):
        cases = [("append", b'{"x":1,"x":2}', ()), ("append", b'\xff', ()),
            ("append", b'{"x":NaN}', ()), ("append", b'{"x":1.0}', ()),
            ("append", b'['*40+b'0'+b']'*40, ()), ("append", b'x' * 1048577, ()),
            ("append", canonical_json({**task(), "runtime_observed": True}), ()),
            ("append", canonical_json(task()), ("--unknown", "secret-path-marker")),
            ("snapshot", b'{"batch":[]}', ()), ("anchor", b'{"anchor_id":"a"}', ())]
        for action, raw, extra in cases:
            with self.subTest(action=action, prefix=raw[:20]):
                self.assert_error(self.call(action, raw=raw, extra=extra))
                self.assertFalse(self.obs.exists())
        result = subprocess.run([sys.executable, "-B", str(CLI)], input=b"", capture_output=True, timeout=15)
        self.assert_error(result, "invalid_arguments")
        self.assert_error(self.call("snapshot"), "store_missing")
        self.assertFalse(self.obs.exists())

    def test_anchor_utf8_external_reference_and_budget(self):
        self.init(); value = {"anchor_id": "anchor:a", "metadata": anchor_metadata(), "body_text": "\u4e2d\u6587\r\noriginal"}
        first = self.assert_ok(self.call("anchor", value), "anchor")
        self.assertEqual(first["body_sha256"], hashlib.sha256(value["body_text"].encode()).hexdigest())
        self.assertEqual(first["source_origin"], "caller_declared")
        external = self.assert_ok(self.call("anchor", {**value, "anchor_id": "anchor:external", "body_text": None}), "anchor")
        self.assertIsNone(external["body_sha256"]); self.assertEqual(external["availability"], "external_reference")
        before = fingerprints(self.obs)
        self.assert_error(self.call("anchor", {**value, "anchor_id": "anchor:large", "body_text": "x" * 65537}), "anchor_too_large")
        self.assertEqual(fingerprints(self.obs), before)
        with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c") as store:
            self.assertEqual(store.read_anchor("anchor:a")[1], value["body_text"].encode())

    def test_snapshot_export_exact_inputs_and_no_partial_errors(self):
        self.init(); self.assert_ok(self.call("append", task()), "append"); self.assert_ok(self.call("append", roster()), "append")
        snapshot = self.assert_ok(self.call("snapshot"), "snapshot")
        export = self.call("export", {"roster_id":"roster:r1","snapshot":snapshot}); output = self.assert_ok(export, "export")
        self.assertEqual(len(output["tasks"]), 1)
        self.assertEqual(export.stdout, self.call("export", {"roster_id":"roster:r1","snapshot":snapshot}).stdout)
        self.assert_error(self.call("export", {"roster_id":"roster:r1","snapshot":snapshot,"extra":True}), "invalid_record")
        self.assert_error(self.call("export", {"roster_id":"roster:r1","snapshot":{**snapshot,"high_water_seq":True}}), "invalid_snapshot")
        self.assert_error(self.call("snapshot", extra=("--data-cutoff","9999-01-01T00:00:00.000Z")), "invalid_snapshot")

    def test_stdout_broken_pipe_committed_append_is_retained(self):
        self.init()
        proc = subprocess.Popen(self.command("append"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            proc.stdout.close(); proc.stdin.write(canonical_json(task())); proc.stdin.close()
            stderr = proc.stderr.read(); self.assertNotEqual(proc.wait(timeout=15), 0)
            self.assertEqual(json.loads(stderr)["code"], "output_unavailable"); self.assertNotIn(b'Traceback', stderr)
            with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c") as store:
                self.assertEqual(store.get_record("task:t1")["seq"], 1)
        finally:
            if proc.poll() is None: proc.kill(); proc.wait()
            proc.stderr.close()

    def test_stderr_broken_pipe_does_not_claim_delivery(self):
        self.init()
        proc = subprocess.Popen(self.command("append"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            proc.stderr.close(); proc.stdin.write(canonical_json(task())); proc.stdin.close()
            stdout = proc.stdout.read(); self.assertNotEqual(proc.wait(timeout=15), 0)
            self.assertEqual(json.loads(stdout)["record"]["record_id"], "task:t1")
            with ObservationStore.open(self.obs, project_id="project:p", checkout_ref="checkout:c") as store:
                self.assertEqual(store.get_record("task:t1")["seq"], 1)
        finally:
            if proc.poll() is None: proc.kill(); proc.wait()
            proc.stdout.close()

    def test_real_cli_end_to_end_and_three_store_fingerprints(self):
        source = self.root / "source.md"; source.write_bytes(b"controlled synthetic source\n")
        before_source = fingerprints(self.root)
        selections = [{"source_path":"source.md","start_line":1,"end_line":1,"expected_sha256":hashlib.sha256(source.read_bytes()).hexdigest()}]
        ordinary_command = [sys.executable,"-B",str(SCRIPTS / "pdc_context_cli.py"),"--project-root",str(self.root),"--project-id","project:p","--task-ref","task:t1"]
        ordinary = subprocess.run(ordinary_command,input=canonical_json(selections),capture_output=True,timeout=15)
        self.assertEqual(ordinary.returncode,0,ordinary.stderr)
        self.assertEqual(fingerprints(self.root),before_source)
        self.assertFalse(self.obs.exists())
        self.assertFalse(self.evidence.exists()); self.assertFalse(self.trace.exists())
        self.init()
        self.assert_ok(self.call("anchor", {"anchor_id":"anchor:basis","metadata":anchor_metadata(kind="artifact"),"body_text":"caller declared artifact check"}), "anchor")
        self.assert_ok(self.call("append", task()), "append"); self.assert_ok(self.call("append", roster()), "append")
        with EvidenceStore.create(self.evidence, project_id="project:p", checkout_ref="checkout:c", project_root=self.root): pass
        oldcli = SCRIPTS / "pdc_query_capture_cli.py"
        result = subprocess.run([sys.executable,"-B",str(oldcli),"init","--evidence-state-dir",str(self.evidence),"--trace-dir",str(self.trace),
            "--project-id","project:p","--checkout-ref","checkout:c"], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        request = {"schema_version":"pdc.query-capture-request.v0","run_id":"run:r1","project_id":"project:p","checkout_ref":"checkout:c",
            "project_root":str(self.root),"task_ref":"task:t1","selections":[{"source_path":"source.md","start_line":1,"end_line":1,"expected_sha256":hashlib.sha256(source.read_bytes()).hexdigest()}]}
        command = [sys.executable,"-B",str(oldcli),"capture","--evidence-state-dir",str(self.evidence),"--trace-dir",str(self.trace)]
        captured = subprocess.run(command,input=canonical_json(request),capture_output=True,timeout=20)
        self.assertEqual(captured.returncode,0,captured.stderr)
        pre_link = {name:fingerprints(path) for name,path in (("evidence",self.evidence),("trace",self.trace),("observation",self.obs))}
        linked = self.assert_ok(self.call("link",link_request()),"link")
        self.assertEqual(linked["record"]["payload"]["run_snapshot"]["status"], "pack_stored")
        self.assert_ok(self.call("append",outcome(artifact_anchor_ids=["anchor:basis"])),"append")
        self.assert_ok(self.call("append",intervention(basis_anchor_ids=["anchor:basis"])),"append")
        self.assert_ok(self.call("append",coverage(completeness="complete",basis_anchor_ids=["anchor:basis"])),"append")
        snapshot = self.assert_ok(self.call("snapshot"),"snapshot")
        report = self.call("export",{"roster_id":"roster:r1","snapshot":snapshot}); self.assert_ok(report,"export")
        pre_read = {name:fingerprints(path) for name,path in (("evidence",self.evidence),("trace",self.trace),("observation",self.obs))}
        replay = self.call("link",link_request()); self.assertEqual(json.loads(replay.stdout),linked)
        repeated = self.call("export",{"roster_id":"roster:r1","snapshot":snapshot}); self.assertEqual(report.stdout,repeated.stdout)
        after = {name:fingerprints(path) for name,path in (("evidence",self.evidence),("trace",self.trace),("observation",self.obs))}
        self.assertEqual(pre_link["evidence"], after["evidence"]); self.assertEqual(pre_link["trace"], after["trace"])
        self.assertNotEqual(pre_link["observation"],after["observation"]); self.assertEqual(pre_read,after)
        self.assertEqual(before_source,fingerprints(self.root))
        print("PDC_OBSERVATION_E2E="+json.dumps({"calls":self.calls,"capture":{"command":command,"stdin_base64":base64.b64encode(canonical_json(request)).decode(),
            "exit_code":captured.returncode,"stdout_base64":base64.b64encode(captured.stdout).decode(),"stderr_base64":base64.b64encode(captured.stderr).decode()},
            "source_before":before_source,"source_after":fingerprints(self.root),"stores_pre_link":pre_link,"stores_pre_read":pre_read,"stores_after":after,
            "ordinary_query":{"command":ordinary_command,"stdin_base64":base64.b64encode(canonical_json(selections)).decode(),"exit_code":ordinary.returncode,
            "stdout_base64":base64.b64encode(ordinary.stdout).decode(),"stderr_base64":base64.b64encode(ordinary.stderr).decode(),"observation_enabled":False,"created_state":False},
            "export_bytes":len(report.stdout),"export_sha256":hashlib.sha256(report.stdout).hexdigest(),"synthetic_only":True},sort_keys=True))


if __name__ == "__main__":
    unittest.main()
