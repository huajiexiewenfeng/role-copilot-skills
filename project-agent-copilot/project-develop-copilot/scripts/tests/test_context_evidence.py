import dataclasses
import hashlib
import json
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
from pdc_context.records import EvidenceError
from pdc_context.store import EvidenceStore
import pdc_context.store as store_module
from test_context_store import make_pack, tree

# Frozen S0 stdout sample, including its terminal LF.
ORIGINAL_S0_SAMPLE = "{\"payload\":{\"capture_origin\":\"runtime_observed\",\"entries\":[{\"end_line\":15,\"source_path\":\"references/2026-08-01-project-develop-copilot-llm-first-deterministic-guardrails-v3.zh.md\",\"source_sha256\":\"2a85217647c4fdf3627b699a5fe24b932e327d950aeb38384f3e3ccf87241d26\",\"start_line\":15,\"text\":\"PDC 继续采用 Skill / LLM-first 架构。模型拥有语义判断、生命周期路由、流程压缩、工具选择、需求权衡和自我纠正权。Python 只保留现有已证明价值的小型工具，并在新的真实故障满足严格门槛时增加一个最小、局部、可移除的 Deterministic Guardrail。\\n\"}],\"observed_scope\":\"selected_source_bytes_only\",\"project_id\":\"role-copilot-skills\",\"schema_version\":\"pdc.context-pack.v0\",\"selection_origin\":\"caller_declared\",\"task_ref\":\"pdc-s0-context-pack-v0\"},\"payload_sha256\":\"0b20b0a024f36b72a71ed8192b8503cacbf1a122cb984262797fc4b3efb2e529\"}\n".encode("utf-8")

CHILD = r'''
import dataclasses,json,pathlib,sys,time
sys.path.insert(0,sys.argv[1])
from pdc_context.store import EvidenceStore
from pdc_context.records import EvidenceError
mode,state,source,project,ready,go=sys.argv[2:]
pathlib.Path(ready).write_text("ready")
deadline=time.monotonic()+5
while not pathlib.Path(go).exists():
    if time.monotonic()>deadline: raise RuntimeError("test barrier timed out")
    time.sleep(0.01)
try:
    if mode=="create":
        with EvidenceStore.create(pathlib.Path(state),project_id=project,checkout_ref="checkout:one",project_root=pathlib.Path(source)) as store:
            result={"status":"ok","binding":dataclasses.asdict(store.binding)}
    else:
        with EvidenceStore.open(pathlib.Path(state),project_id=project,checkout_ref="checkout:one",read_only=False) as store:
            ref=store.put_context_pack("evidence:shared",sys.stdin.buffer.read())
            result={"status":"ok","ref":dataclasses.asdict(ref)}
except EvidenceError as error:
    result={"status":"error","code":error.code}
print(json.dumps(result))
'''


class ContextEvidenceTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / "source"
        self.state = self.base / "state"
        self.emitted = make_pack(self.source)
        self.store = EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source)
        self.addCleanup(self.store.close)

    def error(self, code, function, *args):
        with self.assertRaises(EvidenceError) as caught:
            function(*args)
        self.assertEqual(caught.exception.code, code)

    def reopen(self, **options):
        store = EvidenceStore.open(self.state, project_id="project:one", checkout_ref="checkout:one", **options)
        self.addCleanup(store.close)
        return store

    def body(self, emitted=None):
        expected = self.emitted if emitted is None else emitted
        return next(path for path in self.state.rglob("*") if path.is_file() and path.read_bytes() == expected)

    def database(self):
        return next(self.state.glob("*.sqlite3"))

    def row_count(self):
        with closing(sqlite3.connect(self.database())) as connection:
            return connection.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]

    def test_real_pack_roundtrip_and_input_scope_never_upgrades(self):
        value = json.loads(self.emitted)
        value["payload"]["entries"][0]["source_sha256"] = "f" * 64
        value["payload_sha256"] = hashlib.sha256(canonical_json(value["payload"])).hexdigest()
        supplied = canonical_json(value) + b"\n"
        ref = self.store.put_context_pack("evidence:one", supplied)
        self.assertEqual(ref.storage_origin, "runtime_observed")
        self.assertEqual(ref.input_origin, "caller_supplied")
        self.assertEqual(ref.observed_scope, "stored_pack_bytes_only")
        self.assertEqual(self.reopen().read_context_pack(ref), supplied)
        self.assertEqual(ref.content_sha256, hashlib.sha256(supplied).hexdigest())

    def test_original_s0_sample_roundtrips_byte_for_byte(self):
        sample = ORIGINAL_S0_SAMPLE
        self.store.close()
        self.store = EvidenceStore.create(self.base / "sample-state", project_id="role-copilot-skills", checkout_ref="sample", project_root=self.source)
        self.addCleanup(self.store.close)
        ref = self.store.put_context_pack("original-s0", sample)
        with EvidenceStore.open(self.base / "sample-state", project_id="role-copilot-skills", checkout_ref="sample") as reopened:
            self.assertEqual(reopened.read_context_pack(ref), sample)
        self.assertEqual(ref.content_sha256, "627f6c068a9d2d5f5c59422b8df9cd099f17fab5e77a58749f31617e78e0ea67")

    def test_multiple_sources_order_and_duplicates_survive_historical_read(self):
        other = "另一个来源\r\n".encode("utf-8")
        (self.source / "other.md").write_bytes(other)
        selections = [{"source_path": name, "start_line": 1, "end_line": 1,
                       "expected_sha256": hashlib.sha256((self.source / name).read_bytes()).hexdigest()}
                      for name in ("rules.md", "other.md", "rules.md")]
        emitted = build_pack(self.source, project_id="project:one", task_ref="task:multi", selections=selections)
        ref = self.store.put_context_pack("multi", emitted)
        for name in ("rules.md", "other.md"):
            (self.source / name).unlink()
        self.source.rmdir()
        actual = self.reopen().read_context_pack(ref)
        self.assertEqual(actual, emitted)
        self.assertEqual([e["source_path"] for e in json.loads(actual)["payload"]["entries"]], ["rules.md", "other.md", "rules.md"])

    def test_reference_cannot_cross_real_project_stores(self):
        ref = self.store.put_context_pack("same-id", self.emitted)
        source = self.base / "other-project"
        emitted = make_pack(source, project_id="project:two")
        with EvidenceStore.create(self.base / "other-state", project_id="project:two", checkout_ref="checkout:one", project_root=source) as other:
            other_ref = other.put_context_pack("same-id", emitted)
            self.error("invalid_evidence_ref", other.read_context_pack, ref)
            self.error("invalid_evidence_ref", self.store.read_context_pack, other_ref)

    def test_history_survives_source_modification_and_disappearance(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        (self.source / "rules.md").write_bytes(b"changed\n")
        self.assertEqual(self.reopen().read_context_pack(ref), self.emitted)
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        self.assertEqual(self.reopen().read_context_pack(ref), self.emitted)

    def test_same_id_idempotence_and_other_content_conflict(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        before = tree(self.state)
        second = self.reopen(read_only=False)
        self.assertEqual(second.put_context_pack("evidence:one", self.emitted), ref)
        changed = make_pack(self.source, text="different\n")
        self.error("evidence_conflict", second.put_context_pack, "evidence:one", changed)
        self.assertEqual(tree(self.state), before)
        self.assertEqual(self.row_count(), 1)

    def test_same_id_other_checkout_is_a_conflict(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        self.store.bind_checkout("checkout:two", self.source)
        with EvidenceStore.open(self.state, project_id="project:one", checkout_ref="checkout:two", read_only=False) as other:
            self.error("evidence_conflict", other.put_context_pack, "evidence:one", self.emitted)
            self.error("invalid_evidence_ref", other.read_context_pack, ref)

    def test_foreign_and_forged_references_are_rejected(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        for forged in (dataclasses.replace(ref, project_id="other"), dataclasses.replace(ref, task_ref="other"),
                       dataclasses.replace(ref, content_bytes=True), dataclasses.asdict(ref)):
            self.error("invalid_evidence_ref", self.store.read_context_pack, forged)
        altered = dataclasses.replace(ref)
        object.__setattr__(altered, "input_origin", "runtime_observed")
        self.error("invalid_evidence_ref", self.store.read_context_pack, altered)
        self.error("evidence_missing", self.store.read_context_pack, dataclasses.replace(ref, evidence_id="missing"))

    def test_missing_body_is_not_recaptured_or_repaired(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        self.body().unlink()
        before = tree(self.state)
        self.error("evidence_missing", self.reopen().read_context_pack, ref)
        self.error("evidence_missing", self.store.put_context_pack, "evidence:one", self.emitted)
        self.assertEqual(tree(self.state), before)

    def test_corrupt_body_cannot_be_overwritten_by_retry(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        body = self.body()
        damaged = b"!" + self.emitted[1:]
        body.write_bytes(damaged)
        self.error("evidence_corrupt", self.reopen().read_context_pack, ref)
        self.error("evidence_corrupt", self.store.put_context_pack, "evidence:one", self.emitted)
        self.assertEqual(body.read_bytes(), damaged)

    def test_nonregular_body_has_stable_corruption_error(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        body = self.body()
        body.unlink()
        body.mkdir()
        self.error("evidence_corrupt", self.store.read_context_pack, ref)

    def test_corrupt_reference_metadata_is_rejected(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        with closing(sqlite3.connect(self.database())) as connection, connection:
            value = json.loads(connection.execute("SELECT ref_json FROM evidence").fetchone()[0])
            value["input_origin"] = "runtime_observed"
            connection.execute("UPDATE evidence SET ref_json=?", (json.dumps(value),))
        self.error("store_corrupt", self.store.read_context_pack, ref)

    def test_blob_metadata_does_not_silently_coerce_to_text(self):
        ref = self.store.put_context_pack("evidence:one", self.emitted)
        with closing(sqlite3.connect(self.database())) as connection, connection:
            raw = connection.execute("SELECT ref_json FROM evidence").fetchone()[0]
            connection.execute("UPDATE evidence SET ref_json=?", (raw.encode("utf-8"),))
        self.error("store_corrupt", self.store.read_context_pack, ref)

    def test_failure_before_publication_preserves_old_evidence(self):
        ref = self.store.put_context_pack("old", self.emitted)
        changed = make_pack(self.source, text="new\n")
        with patch.object(store_module.os, "fsync", side_effect=OSError("fixture fsync failure")):
            self.error("store_unavailable", self.store.put_context_pack, "new", changed)
        self.assertEqual(self.row_count(), 1)
        self.assertEqual(self.reopen().read_context_pack(ref), self.emitted)
        self.assertTrue(list(self.state.rglob(".pack-*")))
        self.assertEqual(self.store.put_context_pack("new", changed).content_sha256, hashlib.sha256(changed).hexdigest())

    def test_complete_orphan_after_publish_is_verified_and_reused(self):
        ref = self.store.put_context_pack("old", self.emitted)
        changed = make_pack(self.source, text="new\n")
        with patch.object(store_module, "_commit", side_effect=sqlite3.OperationalError("fixture commit unavailable")):
            self.error("store_unavailable", self.store.put_context_pack, "new", changed)
        self.assertEqual(self.row_count(), 1)
        orphan = self.body(changed)
        self.assertEqual(self.reopen().read_context_pack(ref), self.emitted)
        before = orphan.stat().st_mtime_ns
        with self.reopen(read_only=False) as restarted:
            new = restarted.put_context_pack("new", changed)
        self.assertEqual(orphan.stat().st_mtime_ns, before)
        self.assertEqual(self.reopen().read_context_pack(new), changed)

    def test_corrupt_orphan_is_never_overwritten(self):
        with patch.object(store_module, "_commit", side_effect=OSError("fixture commit failure")):
            self.error("store_unavailable", self.store.put_context_pack, "new", self.emitted)
        orphan = self.body()
        damaged = b"!" + self.emitted[1:]
        orphan.write_bytes(damaged)
        self.error("evidence_corrupt", self.reopen(read_only=False).put_context_pack, "new", self.emitted)
        self.assertEqual(self.row_count(), 0)
        self.assertEqual(orphan.read_bytes(), damaged)

    def test_exception_after_actual_commit_is_reconcilable_by_idempotent_retry(self):
        commit = store_module._commit
        def committed_then_failed(connection):
            commit(connection)
            raise OSError("fixture response failure after commit")
        with patch.object(store_module, "_commit", side_effect=committed_then_failed):
            self.error("store_unavailable", self.store.put_context_pack, "new", self.emitted)
        self.assertEqual(self.row_count(), 1)
        with self.reopen(read_only=False) as restarted:
            ref = restarted.put_context_pack("new", self.emitted)
            self.assertEqual(restarted.read_context_pack(ref), self.emitted)
        self.assertEqual(self.row_count(), 1)

    def children(self, mode, projects, contents):
        gate = self.base / "go"
        processes = []
        ready = []
        try:
            for index, project in enumerate(projects):
                flag = self.base / ("ready-" + str(index))
                ready.append(flag)
                command = [sys.executable, "-B", "-c", CHILD, str(Path(__file__).resolve().parents[1]),
                           mode, str(self.state), str(self.source), project, str(flag), str(gate)]
                processes.append(subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            deadline = time.monotonic() + 5
            while not all(path.exists() for path in ready):
                self.assertLess(time.monotonic(), deadline, "subprocess readiness timed out")
                time.sleep(0.01)
            for process, content in zip(processes, contents):
                process.stdin.write(content)
                process.stdin.close()
                process.stdin = None
            gate.touch()
            results = []
            for process in processes:
                stdout, stderr = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 0, stderr.decode("utf-8", errors="replace"))
                results.append(json.loads(stdout))
            print(json.dumps({"probe": mode, "children": results}, ensure_ascii=False))
            return results
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                process.communicate()

    def test_same_content_across_real_processes_is_one_logical_record(self):
        self.store.close()
        results = self.children("put", ["project:one"] * 2, [self.emitted] * 2)
        self.assertTrue(any(item["status"] == "ok" for item in results))
        for item in results:
            if item["status"] == "error":
                self.assertEqual(item["code"], "store_busy")
        with self.reopen(read_only=False) as store:
            ref = store.put_context_pack("evidence:shared", self.emitted)
            self.assertEqual(store.read_context_pack(ref), self.emitted)
        self.assertEqual(self.row_count(), 1)

    def test_different_content_across_real_processes_keeps_one_winner(self):
        changed = make_pack(self.source, text="different\n")
        self.store.close()
        contents = [self.emitted, changed]
        results = self.children("put", ["project:one"] * 2, contents)
        winners = [index for index, item in enumerate(results) if item["status"] == "ok"]
        self.assertEqual(len(winners), 1)
        self.assertIn(results[1 - winners[0]]["code"], ("evidence_conflict", "store_busy"))
        with self.reopen(read_only=False) as store:
            ref = store.put_context_pack("evidence:shared", contents[winners[0]])
            self.error("evidence_conflict", store.put_context_pack, "evidence:shared", contents[1 - winners[0]])
            self.assertEqual(store.read_context_pack(ref), contents[winners[0]])
        self.assertEqual(self.row_count(), 1)

    def test_concurrent_creation_is_bound_and_retryable(self):
        self.store.close()
        self.state = self.base / "new-state"
        results = self.children("create", ["project:one"] * 2, [b""] * 2)
        self.assertTrue(any(item["status"] == "ok" for item in results), results)
        for item in results:
            if item["status"] == "error":
                self.assertEqual(item["code"], "store_busy")
        with EvidenceStore.create(self.state, project_id="project:one", checkout_ref="checkout:one", project_root=self.source) as retry:
            self.assertEqual(retry.binding.project_id, "project:one")


if __name__ == "__main__":
    unittest.main()
