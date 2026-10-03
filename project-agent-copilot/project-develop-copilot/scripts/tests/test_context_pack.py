import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from pdc_context.pack import PackError, build_pack, canonical_json
import pdc_context.pack as pack_module


class ContextPackTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "project"
        self.source = self.root / "wiki" / "rules.md"
        self.source.parent.mkdir(parents=True)
        self.raw = "项目规范\r\n本模块使用 MyBatis。\r\n".encode("utf-8")
        self.source.write_bytes(self.raw)

    def selection(self, **changes):
        value = {
            "source_path": "wiki/rules.md",
            "start_line": 2,
            "end_line": 2,
            "expected_sha256": hashlib.sha256(self.raw).hexdigest(),
        }
        value.update(changes)
        return value

    def capture(self, selections=None, **options):
        return build_pack(
            self.root,
            project_id="trial-project",
            task_ref="task:fixture-1",
            selections=[self.selection()] if selections is None else selections,
            **options,
        )

    def test_exact_text_digest_and_declaration_boundary(self):
        emitted = self.capture()
        self.assertTrue(emitted.endswith(b"\n"))
        envelope = json.loads(emitted)
        payload = envelope["payload"]
        self.assertEqual(payload["schema_version"], "pdc.context-pack.v0")
        self.assertEqual(payload["project_id"], "trial-project")
        self.assertEqual(payload["task_ref"], "task:fixture-1")
        self.assertEqual(payload["capture_origin"], "runtime_observed")
        self.assertEqual(payload["selection_origin"], "caller_declared")
        self.assertEqual(payload["observed_scope"], "selected_source_bytes_only")
        self.assertEqual(payload["entries"][0]["text"], "本模块使用 MyBatis。\r\n")
        self.assertEqual(
            payload["entries"][0]["source_sha256"],
            hashlib.sha256(self.raw).hexdigest(),
        )
        self.assertEqual(
            envelope["payload_sha256"],
            hashlib.sha256(canonical_json(payload)).hexdigest(),
        )
        self.assertNotIn(str(self.root), emitted.decode("utf-8"))

    def test_deterministic_and_read_only(self):
        before = self.source.read_bytes()
        before_paths = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(self.capture(), self.capture())
        self.assertEqual(before, self.source.read_bytes())
        self.assertEqual(
            before_paths,
            sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*")),
        )

    def test_preserves_selection_order_and_duplicate_content(self):
        selections = [self.selection(), self.selection(start_line=1, end_line=1), self.selection()]
        entries = json.loads(self.capture(selections))["payload"]["entries"]
        self.assertEqual([entry["start_line"] for entry in entries], [2, 1, 2])

    def test_empty_selection_is_an_empty_pack(self):
        self.assertEqual(json.loads(self.capture([]))["payload"]["entries"], [])

    def test_repeated_ranges_share_one_source_capture(self):
        with patch("pdc_context.pack._read_source", wraps=pack_module._read_source) as reader:
            self.capture([self.selection(), self.selection(start_line=1, end_line=1)])
            self.assertEqual(reader.call_count, 1)

    def test_changed_source_is_not_silently_read_as_new_version(self):
        self.source.write_bytes(b"new content\n")
        with self.assertRaisesRegex(PackError, "^source_changed$"):
            self.capture()

    def test_rejects_noncanonical_or_escaping_paths(self):
        for path in ("../outside.md", "/absolute.md", "C:/outside.md", "wiki\\rules.md", "wiki/./rules.md"):
            with self.subTest(path=path), self.assertRaises(PackError):
                self.capture([self.selection(source_path=path)])

    def test_rejects_invalid_ranges_and_extra_fields(self):
        for fields in ({"start_line": True}, {"start_line": 0}, {"end_line": 3}, {"start_line": 2, "end_line": 1}, {"reason": "not part of this contract"}):
            with self.subTest(fields=fields), self.assertRaises(PackError):
                self.capture([self.selection(**fields)])

    def test_rejects_invalid_utf8(self):
        self.source.write_bytes(b"\xff\n")
        selection = self.selection(expected_sha256=hashlib.sha256(b"\xff\n").hexdigest())
        with self.assertRaisesRegex(PackError, "^unsupported_encoding$"):
            self.capture([selection])

    def test_enforces_source_and_output_limits(self):
        with self.assertRaisesRegex(PackError, "^source_too_large$"):
            self.capture(max_source_bytes=4)
        with self.assertRaisesRegex(PackError, "^pack_budget_exceeded$"):
            self.capture(max_pack_bytes=32)

    def test_rejects_oversized_source_budgets(self):
        for budget in (sys.maxsize, 2 ** 100):
            with self.subTest(budget=budget), self.assertRaisesRegex(PackError, "^invalid_budget$"):
                self.capture(max_source_bytes=budget)

    def test_supported_source_budget_boundary_preserves_tiny_source_capture(self):
        expected = self.capture()
        with patch("pdc_context.pack._read_source", wraps=pack_module._read_source) as reader:
            self.assertEqual(self.capture(max_source_bytes=sys.maxsize - 1), expected)
            self.assertEqual(reader.call_count, 1)

    def test_invalid_ids_budgets_and_selection_counts(self):
        with self.assertRaises(PackError):
            build_pack(self.root, project_id="not a valid id", task_ref="t", selections=[])
        with self.assertRaises(PackError):
            self.capture(max_pack_bytes=True)
        with self.assertRaises(PackError):
            self.capture([self.selection()] * 65)

    def test_missing_roots_sources_and_nonregular_files_have_stable_errors(self):
        for root in (self.base / "absent", self.source, None):
            with self.subTest(root=root), self.assertRaisesRegex(PackError, "^invalid_project_root$"):
                build_pack(root, project_id="trial", task_ref="task:test", selections=[])
        with self.assertRaisesRegex(PackError, "^source_unavailable$"):
            self.capture([self.selection(source_path="wiki/absent.md")])
        with self.assertRaisesRegex(PackError, "^not_regular_file$"):
            self.capture([self.selection(source_path="wiki")])

    def test_selection_shapes_and_digest_values_have_stable_errors(self):
        for selections in ({}, (), [None], [dict(self.selection(), extra="value")]):
            with self.subTest(selections=selections), self.assertRaisesRegex(PackError, "^invalid_selection$"):
                self.capture(selections)
        for digest in (None, "", "a" * 63, "A" * 64, "g" * 64):
            with self.subTest(digest=digest), self.assertRaisesRegex(PackError, "^invalid_source_digest$"):
                self.capture([self.selection(expected_sha256=digest)])

    def test_budget_boundaries_include_full_envelope_and_final_newline(self):
        emitted = self.capture(max_source_bytes=len(self.raw))
        self.assertEqual(self.capture(max_pack_bytes=len(emitted)), emitted)
        with self.assertRaisesRegex(PackError, "^pack_budget_exceeded$"):
            self.capture(max_pack_bytes=len(emitted) - 1)
        self.assertEqual(len(json.loads(self.capture([self.selection()] * 64))["payload"]["entries"]), 64)
        for budget in (0, -1, True, 1.5):
            with self.subTest(budget=budget), self.assertRaisesRegex(PackError, "^invalid_budget$"):
                self.capture(max_source_bytes=budget)

    def test_mixed_line_endings_and_unicode_content_are_preserved(self):
        self.raw = "\ufeff首行\r\n第二行\n第三行\r末行\u0085\u2028".encode("utf-8")
        self.source.write_bytes(self.raw)
        entries = json.loads(self.capture([
            self.selection(start_line=1, end_line=4),
            self.selection(start_line=4, end_line=4),
        ]))["payload"]["entries"]
        self.assertEqual(entries[0]["text"].encode("utf-8"), self.raw)
        self.assertEqual(entries[1]["text"], "末行\u0085\u2028")

    def test_each_cached_selection_still_checks_its_expected_version(self):
        selections = [self.selection(), self.selection(expected_sha256="0" * 64)]
        with patch("pdc_context.pack._read_source", wraps=pack_module._read_source) as reader:
            with self.assertRaisesRegex(PackError, "^source_changed$"):
                self.capture(selections)
            self.assertEqual(reader.call_count, 1)

    def test_symlink_outside_root_is_rejected_when_host_supports_it(self):
        outside = self.base / "outside.md"
        outside.write_bytes(self.raw)
        alias = self.root / "alias.md"
        try:
            os.symlink(outside, alias)
        except (OSError, NotImplementedError):
            self.skipTest("host cannot create symlinks; isolation is not certified by this test")
        with self.assertRaisesRegex(PackError, "^outside_root$"):
            self.capture([self.selection(source_path="alias.md")])


if __name__ == "__main__":
    unittest.main()
