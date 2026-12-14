import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ProjectTaskDispatchIntegrationContractTest(unittest.TestCase):
    def test_child_skill_ships_complete_lossless_task_package_contract(self):
        child = SKILL_ROOT / "project-task-dispatch"
        required = {
            "SKILL.md",
            "agents/openai.yaml",
            "templates/shared-baseline.md",
            "templates/project-task-spec.md",
            "templates/handoff.md",
            "templates/worker-initial-message.md",
            "templates/worker-rework-message.md",
            "templates/reviewer-message.md",
            "references/routing.md",
            "references/task-package-protocol.md",
            "references/development-receipt.md",
            "references/task-control-plane.md",
            "references/manager-runtime.md",
            "references/manifest-v2.md",
            "references/dashboard-runtime.md",
            "schemas/dispatch-manifest-v2.schema.json",
            "scripts/task_package.py",
            "scripts/task_control.py",
            "scripts/legacy_receipt.py",
            "scripts/manifest_v2.py",
            "scripts/native_thread_adapter.py",
            "scripts/manager_lease.py",
            "scripts/status_view.py",
            "scripts/dashboard_view.py",
            "scripts/dashboard_runtime.py",
            "scripts/render_status_png.mjs",
            "tests/test_task_package.py",
            "tests/test_task_control.py",
            "tests/test_task_control_v2.py",
            "tests/test_legacy_receipt_v2.py",
            "tests/test_manifest_v2.py",
            "tests/test_native_thread_adapter.py",
            "tests/test_manager_lease.py",
            "tests/test_scheduler.py",
            "tests/test_status_view.py",
            "tests/test_dashboard_view.py",
            "tests/test_dashboard_runtime.py",
            "tests/test_skill_contract.py",
            "tests/v2_fixture.py",
            "evals/evals.json",
            "evals/trigger-evals.json",
        }
        actual = {
            path.relative_to(child).as_posix()
            for path in child.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix != ".pyc"
        }
        self.assertSetEqual(actual, required)

    def test_parent_preserves_owner_and_requires_explicit_dispatch_selection(self):
        router = read(SKILL_ROOT / "SKILL.md")
        ownership = router.split("## Orchestration Ownership\n", 1)[1].split("\n## ", 1)[0]
        for token in (
            "Manager retains member creation, scheduling, rework",
            "preserve its manifest and logical Manager",
            "requires the user to select that skill by name",
            "Generic dispatch/cross-project wording",
            "An assigned Worker using PDC keeps its Worker role",
            "Project-local finish/review is evidence, not team approval",
        ):
            with self.subTest(token=token):
                self.assertIn(token, ownership)
        self.assertNotIn("## Cross-Project Task Dispatch Trigger", router)
        self.assertIn(
            "allow_implicit_invocation: false",
            read(SKILL_ROOT / "project-task-dispatch/agents/openai.yaml"),
        )
        child = read(SKILL_ROOT / "project-task-dispatch/SKILL.md")
        for token in ("explicit delivery-only request", "use Managed Development", "Awaited Dispatch"):
            with self.subTest(mode_contract=token):
                self.assertIn(token, child)

    def test_english_and_chinese_readmes_publish_the_child_skill(self):
        for path in (
            REPOSITORY_ROOT / "README.md",
            REPOSITORY_ROOT / "README.zh.md",
            SKILL_ROOT / "README.md",
            SKILL_ROOT / "README.zh.md",
        ):
            with self.subTest(path=path):
                self.assertIn("project-task-dispatch", read(path))


if __name__ == "__main__":
    unittest.main()
