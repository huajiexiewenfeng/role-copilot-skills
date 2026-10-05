import hashlib
import sqlite3
import sys
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc_context.pack import build_pack
from pdc_context.records import EvidenceError
from pdc_context.store import EvidenceStore
import pdc_context.store as store_module


def make_pack(root, project_id="project:one", text="首行\r\nMyBatis 约定\n末行\r"):
    root.mkdir(exist_ok=True)
    raw = text.encode("utf-8")
    (root / "rules.md").write_bytes(raw)
    return build_pack(root, project_id=project_id, task_ref="task:one", selections=[{
        "source_path": "rules.md", "start_line": 1,
        "end_line": len(raw.splitlines()), "expected_sha256": hashlib.sha256(raw).hexdigest(),
    }] * 2)


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


class ContextStoreTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / "source"
        self.state = self.base / "state"
        self.emitted = make_pack(self.source)

    def create(self, **changes):
        options = {"project_id": "project:one", "checkout_ref": "checkout:one", "project_root": self.source}
        options.update(changes)
        store = EvidenceStore.create(self.state, **options)
        self.addCleanup(store.close)
        return store

    def open(self, **changes):
        options = {"project_id": "project:one", "checkout_ref": "checkout:one"}
        options.update(changes)
        store = EvidenceStore.open(self.state, **options)
        self.addCleanup(store.close)
        return store

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(EvidenceError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def database(self):
        return next(self.state.glob("*.sqlite3"))

    def test_create_close_reopen_and_context_manager(self):
        before = tree(self.source)
        with self.create() as store:
            ref = store.put_context_pack("evidence:one", self.emitted)
            self.assertEqual(store.binding.project_id, "project:one")
            self.assertEqual(Path(store.binding.project_root), self.source.resolve())
        store.close()
        with self.open() as reopened:
            self.assertEqual(reopened.read_context_pack(ref), self.emitted)
        self.assertEqual(tree(self.source), before)

    def test_matching_create_is_idempotent(self):
        store = self.create()
        ref = store.put_context_pack("evidence:one", self.emitted)
        before = tree(self.state)
        again = self.create()
        self.assertEqual(again.binding, store.binding)
        self.assertEqual(again.put_context_pack("evidence:one", self.emitted), ref)
        self.assertEqual(tree(self.state), before)

    def test_project_conflict_does_not_change_existing_store(self):
        self.create()
        before = tree(self.state)
        self.error("binding_conflict", self.create, project_id="project:two")
        self.error("binding_conflict", self.open, project_id="project:two")
        self.assertEqual(tree(self.state), before)

    def test_checkout_conflict_and_explicit_new_binding(self):
        store = self.create()
        second = self.base / "other-source"
        second.mkdir()
        self.error("binding_conflict", self.create, project_root=second)
        self.error("binding_conflict", self.create, checkout_ref="checkout:two", project_root=second)
        binding = store.bind_checkout("checkout:two", second)
        self.assertEqual(store.bind_checkout("checkout:two", second), binding)
        self.assertEqual(store.binding.checkout_ref, "checkout:one")
        self.error("binding_conflict", store.bind_checkout, "checkout:one", second)
        self.assertEqual(self.open(checkout_ref="checkout:two").binding, binding)
        self.error("binding_conflict", self.open, checkout_ref="checkout:absent")

    def test_state_and_project_roots_must_be_separate(self):
        for state in (self.source, self.source / "runtime", self.base):
            with self.subTest(state=state):
                before = tree(self.base)
                self.error("state_in_project", EvidenceStore.create, state,
                           project_id="p", checkout_ref="c", project_root=self.source)
                self.assertEqual(tree(self.base), before)
        store = self.create()
        self.error("state_in_project", store.bind_checkout, "c", self.state)

    def test_invalid_roots_and_state_paths_are_stable(self):
        for root in (None, self.base / "absent", self.source / "rules.md"):
            self.error("invalid_project_root", self.create, project_root=root)
        self.error("invalid_state_dir", EvidenceStore.create, None,
                   project_id="p", checkout_ref="c", project_root=self.source)
        self.error("invalid_state_dir", EvidenceStore.create, self.source / "rules.md",
                   project_id="p", checkout_ref="c", project_root=self.source)
        self.assertFalse(self.state.exists())

    def test_nonstore_directory_is_not_overwritten(self):
        self.state.mkdir()
        (self.state / "keep.txt").write_bytes(b"unrelated")
        before = tree(self.state)
        self.error("invalid_state_dir", self.create)
        self.assertEqual(tree(self.state), before)

    def test_open_missing_store_is_strictly_read_only(self):
        before = tree(self.base)
        self.error("store_missing", self.open)
        self.error("store_missing", self.open, read_only=False)
        self.assertEqual(tree(self.base), before)
        self.assertFalse(self.state.exists())

    def test_default_read_only_handle_rejects_writes(self):
        self.create().close()
        readonly = self.open()
        before = tree(self.state)
        self.error("store_read_only", readonly.put_context_pack, "evidence:one", self.emitted)
        self.error("store_read_only", readonly.bind_checkout, "checkout:two", self.source)
        self.assertEqual(tree(self.state), before)
        with self.open(read_only=True) as explicit:
            self.error("store_read_only", explicit.put_context_pack, "evidence:one", self.emitted)
            self.error("store_read_only", explicit.bind_checkout, "checkout:two", self.source)
        self.assertEqual(tree(self.state), before)

    def test_open_rejects_non_boolean_modes_before_state_or_database_access(self):
        self.create().close()
        before = tree(self.base)
        for value in (None, 0, 0.0, "", [], {}, 1, 1.0, "false"):
            with self.subTest(value=value):
                with patch.object(store_module, "_state_path", wraps=store_module._state_path) as state_path:
                    with patch.object(store_module, "_connect", wraps=store_module._connect) as connect:
                        self.error("invalid_read_only", self.open, read_only=value)
                    connect.assert_not_called()
                state_path.assert_not_called()
                self.assertEqual(tree(self.base), before)

    def test_invalid_read_mode_is_rejected_before_converting_supplied_path(self):
        class UnreadablePath:
            def __fspath__(self):
                raise AssertionError("state path must not be accessed")

        for value in (None, 0, 0.0, "", [], {}, 1, 1.0, "false"):
            with self.subTest(value=value):
                self.error(
                    "invalid_read_only", EvidenceStore.open, UnreadablePath(),
                    project_id="project:one", checkout_ref="checkout:one", read_only=value,
                )
                self.assertFalse(self.state.exists())

    def test_open_and_history_read_issue_no_database_writes(self):
        store = self.create()
        ref = store.put_context_pack("evidence:one", self.emitted)
        store.close()
        before = tree(self.state)
        statements = []
        connect = sqlite3.connect
        def traced(*args, **kwargs):
            connection = connect(*args, **kwargs)
            connection.set_trace_callback(statements.append)
            return connection
        with patch.object(store_module.sqlite3, "connect", side_effect=traced):
            with self.open() as readonly:
                self.assertEqual(readonly.read_context_pack(ref), self.emitted)
        self.assertTrue(statements)
        self.assertTrue(all(sql.split()[0].upper() in ("SELECT", "PRAGMA") for sql in statements), statements)
        self.assertEqual(tree(self.state), before)

    def test_read_write_reopen_is_explicit(self):
        self.create().close()
        store = self.open(read_only=False)
        ref = store.put_context_pack("evidence:one", self.emitted)
        self.assertEqual(self.open().read_context_pack(ref), self.emitted)

    def test_budget_is_validated_before_creation_and_persisted(self):
        for budget in (True, 0, -1, 1.5, sys.maxsize, 2 ** 100):
            self.error("invalid_budget", self.create, max_evidence_bytes=budget)
            self.assertFalse(self.state.exists())
        self.create(max_evidence_bytes=len(self.emitted)).close()
        store = self.open(read_only=False)
        ref = store.put_context_pack("evidence:one", self.emitted)
        self.assertEqual(self.open().read_context_pack(ref), self.emitted)
        self.error("binding_conflict", self.create)

    def test_invalid_input_is_rejected_without_mutation(self):
        store = self.create()
        before = tree(self.state)
        self.error("invalid_id", store.put_context_pack, "../escape", self.emitted)
        self.error("invalid_pack", store.put_context_pack, "e", b"{}")
        self.error("binding_conflict", store.put_context_pack, "e", make_pack(self.source, project_id="other"))
        self.assertEqual(tree(self.state), before)
        readonly = self.open()
        self.error("invalid_id", readonly.put_context_pack, "../escape", self.emitted)

    def test_binding_api_ids_are_validated_before_writes(self):
        for value in (None, True, "", "not valid", "x" * 129):
            with self.subTest(value=value):
                self.error("invalid_id", self.create, project_id=value)
                self.error("invalid_id", self.create, checkout_ref=value)
                self.assertFalse(self.state.exists())
        store = self.create()
        before = tree(self.state)
        self.error("invalid_id", store.bind_checkout, "not valid", self.source)
        self.assertEqual(tree(self.state), before)

    def test_small_persisted_budget_rejects_large_input(self):
        store = self.create(max_evidence_bytes=64)
        before = tree(self.state)
        self.error("evidence_too_large", store.put_context_pack, "e", self.emitted)
        self.assertEqual(tree(self.state), before)

    def test_unknown_schema_is_not_migrated(self):
        self.create().close()
        with closing(sqlite3.connect(self.database())) as connection, connection:
            connection.execute("PRAGMA user_version=999")
        before = tree(self.state)
        self.error("unsupported_schema", self.open)
        self.error("unsupported_schema", self.create)
        self.assertEqual(tree(self.state), before)

    def test_corrupt_sqlite_is_not_repaired(self):
        self.create().close()
        self.database().write_bytes(b"not a sqlite database")
        before = tree(self.state)
        self.error("store_corrupt", self.open)
        self.error("store_corrupt", self.create)
        self.assertEqual(tree(self.state), before)

    def test_missing_schema_table_is_store_corrupt(self):
        self.create().close()
        with closing(sqlite3.connect(self.database())) as connection, connection:
            table = connection.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchone()[0]
            self.assertTrue(table.isidentifier())
            connection.execute('DROP TABLE "' + table + '"')
        self.error("store_corrupt", self.open)

    def test_sqlite_lock_wait_is_bounded_and_caller_can_retry(self):
        store = self.create()
        blocker = sqlite3.connect(self.database(), isolation_level=None)
        self.addCleanup(blocker.close)
        blocker.execute("BEGIN IMMEDIATE")
        started = time.monotonic()
        self.error("store_busy", store.put_context_pack, "e", self.emitted)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 2.5)
        blocker.rollback()
        ref = store.put_context_pack("e", self.emitted)
        self.assertEqual(store.read_context_pack(ref), self.emitted)

    def test_database_unavailable_has_stable_error(self):
        self.create().close()
        with patch.object(store_module.sqlite3, "connect", side_effect=sqlite3.OperationalError("unable to open database file")):
            self.error("store_unavailable", self.open)

    def test_failed_create_closes_connection_after_binding_conflict(self):
        self.create()
        second = self.base / "second"
        second.mkdir()
        connections = []
        connect = store_module._connect
        def tracked(*args, **kwargs):
            connection = connect(*args, **kwargs)
            connections.append(connection)
            self.addCleanup(connection.close)
            return connection
        with patch.object(store_module, "_connect", side_effect=tracked):
            self.error("binding_conflict", self.create, project_root=second)
        self.assertEqual(len(connections), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            connections[0].execute("SELECT 1")

    def test_history_open_does_not_require_source_root(self):
        store = self.create()
        ref = store.put_context_pack("e", self.emitted)
        store.close()
        (self.source / "rules.md").unlink()
        self.source.rmdir()
        self.assertEqual(self.open().read_context_pack(ref), self.emitted)

    def test_state_directory_with_spaces_and_close_idempotence(self):
        self.state = self.base / "state with spaces"
        store = self.create()
        ref = store.put_context_pack("e", self.emitted)
        store.close()
        store.close()
        self.error("store_unavailable", store.read_context_pack, ref)
        self.assertEqual(self.open().read_context_pack(ref), self.emitted)


if __name__ == "__main__":
    unittest.main()
