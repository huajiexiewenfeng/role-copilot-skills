import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

CLI = Path(__file__).resolve().parents[1] / "pdc_context_cli.py"


class ContextPackCliTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "project"
        self.root.mkdir()
        self.source = self.root / "rules.md"
        self.raw = "本模块持久化约定：MyBatis。\n".encode("utf-8")
        self.source.write_bytes(self.raw)
        self.selection = {
            "source_path": "rules.md",
            "start_line": 1,
            "end_line": 1,
            "expected_sha256": hashlib.sha256(self.raw).hexdigest(),
        }

    def command(self):
        return [
            sys.executable, "-B", str(CLI), "--project-root", str(self.root),
            "--project-id", "trial-project", "--task-ref", "task:cli-test",
        ]

    def call(self, content: bytes, *extra_args):
        return subprocess.run(
            [*self.command(), *extra_args],
            input=content, capture_output=True, timeout=10, check=False,
        )

    def manifest(self):
        return json.dumps([self.selection], ensure_ascii=False).encode("utf-8")

    def test_cli_emits_actual_utf8_pack_without_project_writes(self):
        before = self.source.read_bytes()
        paths = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        result = self.call(self.manifest())
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(result.stderr, b"")
        envelope = json.loads(result.stdout)
        payload = envelope["payload"]
        self.assertEqual(payload["entries"][0]["text"].encode("utf-8"), self.raw)
        expected_payload_bytes = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
        self.assertEqual(envelope["payload_sha256"], hashlib.sha256(expected_payload_bytes).hexdigest())
        self.assertEqual(
            result.stdout,
            json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n",
        )
        self.assertEqual(self.call(self.manifest()).stdout, result.stdout)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(paths, sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*")))

    def test_changed_source_returns_error_without_partial_body(self):
        self.source.write_bytes(b"changed\n")
        result = self.call(self.manifest())
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["reason"], "source_changed")

    def test_malformed_input_is_not_echoed(self):
        marker = b"private-fixture-marker-not-valid-json"
        result = self.call(marker)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["reason"], "invalid_manifest")
        self.assertNotIn(marker, result.stderr)

    def test_duplicate_manifest_keys_are_rejected(self):
        result = self.call(b'[{"source_path":"a","source_path":"b"}]')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["reason"], "duplicate_manifest_key")

    def test_input_limit_is_enforced(self):
        result = self.call(b" " * (1024 * 1024 + 1))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["reason"], "manifest_too_large")

    def test_help_does_not_require_project_or_stdin(self):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "--help"],
            input=b"", capture_output=True, timeout=10, check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"--project-root", result.stdout)

    def test_invalid_utf8_deep_json_and_wrong_selection_shapes(self):
        cases = [
            (b"\xff", "invalid_manifest"),
            (b"[" * 10000 + b"]" * 10000, "invalid_manifest"),
            (b"null", "invalid_selection"),
            (b"{}", "invalid_selection"),
            (b"[true]", "invalid_selection"),
        ]
        for content, reason in cases:
            with self.subTest(reason=reason, input_length=len(content)):
                result = self.call(content)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(json.loads(result.stderr), {"status": "capture_error", "reason": reason})

    def test_failure_in_later_selection_emits_no_first_entry(self):
        selections = [self.selection, dict(self.selection, source_path="absent.md")]
        result = self.call(json.dumps(selections).encode("utf-8"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["reason"], "source_unavailable")
        self.assertNotIn(self.raw.rstrip(), result.stderr)

    def test_budget_failure_is_structured_and_does_not_emit_content(self):
        result = self.call(self.manifest(), "--max-pack-bytes", "32")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr), {"status": "capture_error", "reason": "pack_budget_exceeded"})

    def test_rejects_oversized_source_budgets(self):
        for budget in (sys.maxsize, 2 ** 100):
            with self.subTest(budget=budget):
                result = self.call(self.manifest(), "--max-source-bytes", str(budget))
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(json.loads(result.stderr), {"status": "capture_error", "reason": "invalid_budget"})

    def test_supported_source_budget_boundary_preserves_tiny_source_capture(self):
        expected = self.call(self.manifest())
        self.assertEqual(expected.returncode, 0)
        result = self.call(self.manifest(), "--max-source-bytes", str(sys.maxsize - 1))
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout, expected.stdout)

    def test_empty_manifest_returns_empty_pack(self):
        result = self.call(b"[]")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["payload"]["entries"], [])
        self.assertEqual(result.stderr, b"")

    def test_argument_errors_follow_argparse(self):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI)],
            input=b"", capture_output=True, timeout=10, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"required", result.stderr)
        self.assertNotIn(b"capture_error", result.stderr)

    def test_closed_stdout_is_a_nonzero_exit(self):
        with subprocess.Popen(
            self.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as process:
            process.stdout.close()
            process.stdout = None
            _, stderr = process.communicate(input=self.manifest(), timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertNotIn(b"capture_error", stderr)


if __name__ == "__main__":
    unittest.main()
