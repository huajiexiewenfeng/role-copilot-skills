import dataclasses
import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from pdc_context.pack import build_pack, canonical_json
from pdc_context.records import EvidenceError, EvidenceRef, PackDescriptor, ProjectBinding
from pdc_context.evidence import validate_context_pack


class ContextRecordsTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "source"
        self.root.mkdir()
        self.raw = "首行\r\nMyBatis 项目约定\n末行\r".encode("utf-8")
        (self.root / "rules.md").write_bytes(self.raw)
        self.selection = {
            "source_path": "rules.md", "start_line": 1, "end_line": 3,
            "expected_sha256": hashlib.sha256(self.raw).hexdigest(),
        }
        self.emitted = build_pack(
            self.root, project_id="project:one", task_ref="task:one",
            selections=[self.selection, self.selection],
        )

    def error(self, code, *emitted, **options):
        with self.assertRaises(EvidenceError) as caught:
            validate_context_pack(emitted[0] if emitted else self.emitted, **options)
        self.assertEqual(caught.exception.code, code)

    def changed(self, edit):
        value = json.loads(self.emitted)
        edit(value)
        if "payload_sha256" in value:
            value["payload_sha256"] = hashlib.sha256(canonical_json(value["payload"])).hexdigest()
        return canonical_json(value) + b"\n"

    def test_real_s0_bytes_have_both_digests(self):
        descriptor = validate_context_pack(self.emitted)
        self.assertIs(type(descriptor), PackDescriptor)
        self.assertEqual(descriptor.project_id, "project:one")
        self.assertEqual(descriptor.task_ref, "task:one")
        self.assertEqual(descriptor.content_bytes, len(self.emitted))
        self.assertEqual(descriptor.content_sha256, hashlib.sha256(self.emitted).hexdigest())
        self.assertEqual(descriptor.payload_sha256, json.loads(self.emitted)["payload_sha256"])

    def test_empty_pack_is_valid(self):
        emitted = build_pack(self.root, project_id="p", task_ref="t", selections=[])
        self.assertEqual(validate_context_pack(emitted).content_bytes, len(emitted))

    def test_validation_does_not_depend_on_source_files(self):
        before = self.emitted
        (self.root / "rules.md").unlink()
        self.root.rmdir()
        self.assertEqual(validate_context_pack(before).content_sha256, hashlib.sha256(before).hexdigest())

    def test_records_are_immutable_and_ref_scope_is_fixed(self):
        descriptor = validate_context_pack(self.emitted)
        ref = EvidenceRef(
            project_id="p", checkout_ref="c", evidence_id="e", task_ref="t",
            content_sha256=descriptor.content_sha256, content_bytes=descriptor.content_bytes,
            payload_sha256=descriptor.payload_sha256,
        )
        binding = ProjectBinding(project_id="p", checkout_ref="c", project_root=str(self.root))
        for record, field in ((descriptor, "task_ref"), (ref, "evidence_id"), (binding, "project_id")):
            with self.subTest(record=type(record).__name__), self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(record, field, "changed")
        self.assertEqual(ref.schema_version, "pdc.evidence-ref.v0")
        self.assertEqual(ref.kind, "context_pack")
        self.assertEqual(ref.storage_origin, "runtime_observed")
        self.assertEqual(ref.input_origin, "caller_supplied")
        self.assertEqual(ref.observed_scope, "stored_pack_bytes_only")

    def test_budget_validation_and_full_bytes_boundary(self):
        for budget in (True, 0, -1, 1.5, sys.maxsize, 2 ** 100):
            with self.subTest(budget=budget):
                self.error("invalid_budget", max_bytes=budget)
        self.assertEqual(validate_context_pack(self.emitted, max_bytes=len(self.emitted)).content_bytes, len(self.emitted))
        self.assertEqual(validate_context_pack(self.emitted, max_bytes=sys.maxsize - 1).content_bytes, len(self.emitted))
        self.error("evidence_too_large", max_bytes=len(self.emitted) - 1)

    def test_input_must_be_complete_utf8_bytes(self):
        for value in (None, "{}", bytearray(self.emitted), 1, b"", b"\xff", b"{}", b"\xef\xbb\xbf" + self.emitted):
            with self.subTest(value_type=type(value).__name__):
                self.error("invalid_pack", value)
        self.error("invalid_pack", b"[" * 10000 + b"]" * 10000)

    def test_duplicate_keys_at_each_level_are_invalid(self):
        for field in (b'"payload":', b'"project_id":', b'"text":'):
            modified = self.emitted.replace(field, field + b'null,' + field, 1)
            self.error("invalid_pack", modified)

    def test_exact_envelope_and_payload_fields(self):
        edits = [
            lambda v: v.update(extra=1), lambda v: v.pop("payload_sha256"),
            lambda v: v["payload"].update(extra=1), lambda v: v["payload"].pop("task_ref"),
            lambda v: v.update(payload=[]),
        ]
        for edit in edits:
            with self.subTest(edit=edit):
                self.error("invalid_pack", self.changed(edit))

    def test_origin_schema_and_ids_have_strict_shapes(self):
        cases = [("schema_version", "other"), ("capture_origin", "caller_declared"),
                 ("selection_origin", "runtime_observed"), ("observed_scope", "query_executed"),
                 ("project_id", "not valid"), ("project_id", True), ("task_ref", "")]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.error("invalid_pack", self.changed(lambda v: v["payload"].update({key: value})))

    def test_entries_ranges_paths_and_types_are_strict(self):
        cases = [("start_line", True), ("start_line", 0), ("end_line", 0), ("end_line", 1.5),
                 ("source_path", "../escape"), ("source_path", "/absolute"),
                 ("source_path", "a\\b"), ("source_path", "C:/file"), ("source_path", "a/./b"),
                 ("source_sha256", "A" * 64), ("source_sha256", False), ("text", []), ("extra", 1)]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.error("invalid_pack", self.changed(lambda v: v["payload"]["entries"][0].update({key: value})))
        for entries in ({}, [None], [json.loads(self.emitted)["payload"]["entries"][0]] * 65):
            self.error("invalid_pack", self.changed(lambda v: v["payload"].update(entries=entries)))

    def test_digest_mismatch_and_noncanonical_bytes_are_rejected(self):
        value = json.loads(self.emitted)
        value["payload_sha256"] = "0" * 64
        self.error("pack_digest_mismatch", canonical_json(value) + b"\n")
        for emitted in (self.emitted[:-1], self.emitted + b"\n", self.emitted[:-1] + b"\r\n",
                        json.dumps(json.loads(self.emitted)).encode("utf-8") + b"\n"):
            self.error("invalid_pack", emitted)


if __name__ == "__main__":
    unittest.main()
