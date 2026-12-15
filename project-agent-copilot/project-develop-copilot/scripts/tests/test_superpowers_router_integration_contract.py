import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[2]


def read(relative_path: str) -> str:
    return (SKILL_ROOT / relative_path).read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    start = text.find(heading)
    if start < 0:
        raise AssertionError(f"missing section: {heading}")
    body_start = start + len(heading)
    next_heading = text.find("\n## ", body_start)
    return text[body_start:] if next_heading < 0 else text[body_start:next_heading]


class SuperpowersRouterIntegrationContractTest(unittest.TestCase):
    def test_team_membership_alone_does_not_own_independent_work(self):
        for path in ("SKILL.md", "references/lifecycle-router.md"):
            with self.subTest(path=path):
                text = read(path)
                self.assertIn("independent user request", text)
                self.assertIn("directly to the user", text)
                self.assertIn("PDC Dispatch", text)
                self.assertIn("Manager", text)
        self.assertIn("no team activation", read("SKILL.md"))

    def test_uninitialized_project_defers_advisory_bridges_until_pdc_is_ready(self):
        router = read("SKILL.md")
        first_check = section(router, "## Required First Check").lower()
        self.assertLess(
            first_check.index("run the initialization gate"),
            first_check.index("invoke one primary stage skill"),
        )

        bridge_boundary = section(
            read("references/superpowers-bridge.md"),
            "## Boundary",
        )
        self.assertIn(
            "Project Develop Copilot initialization and lifecycle gates take "
            "precedence over Superpowers advisory workflow routing.",
            bridge_boundary,
        )
        self.assertIn(
            "Do not resolve or invoke an advisory workflow Skill before the "
            "Initialization Gate and Context Recovery Gate allow it.",
            bridge_boundary,
        )

    def test_bug_route_scopes_pdc_evidence_before_systematic_debugging(self):
        project_fix = read("project-fix/SKILL.md")
        debugging_rule = section(
            project_fix,
            "## Anti-Corruption Debugging Rule",
        )
        self.assertLess(
            debugging_rule.index("Run Context Recovery Gate."),
            debugging_rule.index(
                "Bridge to systematic-debugging only after evidence and scoped "
                "context are captured."
            ),
        )

        handoff = project_fix[
            project_fix.index("## Context Handoff") :
            project_fix.index("## Return Handoff")
        ]
        for field in (
            "- active_sources:",
            "- active_scope:",
            "- read_only_scope:",
            "- candidate_scope:",
            "- excluded_scope:",
            "- current_gate:",
            "- requested_stage_or_bridge:",
        ):
            with self.subTest(field=field):
                self.assertIn(field, handoff)

        bridge_points = section(
            read("references/superpowers-bridge.md"),
            "## Bridge Points",
        )
        self.assertIn(
            "After bug evidence and scoped context are captured, use "
            "systematic-debugging.",
            bridge_points,
        )

    def test_develop_and_fix_share_one_tdd_decision_before_edits(self):
        bridge = read("references/superpowers-bridge.md")
        points = section(bridge, "## Bridge Points")
        mvp = read("references/develop-fix-mvp.md")
        for stage in ("project-develop", "project-fix"):
            with self.subTest(stage=stage):
                entry = read(f"{stage}/SKILL.md")
                row = next(line for line in points.splitlines() if f"`{stage}`" in line)
                self.assertIn("#testing-and-verification", row)
                self.assertIn("superpowers-bridge.md#testing-and-verification", entry)
                self.assertNotIn("Use test-driven-development for regression coverage when feasible", entry)
        self.assertEqual(mvp.count("superpowers-bridge.md#testing-and-verification"), 2)
        for document in (points, mvp):
            self.assertNotIn("test-driven-development before code-facing implementation", document)
            self.assertNotIn("Use test-driven-development for regression coverage when feasible", document)

    def test_frontier_uses_existing_policy_without_changing_legacy_or_required_checks(self):
        policy = section(read("references/superpowers-bridge.md"), "## Testing and verification")
        for rule in (
            "effective_profile=frontier", "using-superpowers/references/frontier-checks.md",
            "only when selected or required", "existing coverage",
            "`full`", "unresolved", "high risk", "`off`",
            "before code-facing implementation", "regression coverage is feasible",
            "full TDD retains the project suite requirement",
            "verification-before-completion", "raw results", "independent reruns",
            "Verification Gate",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, policy)

    def test_same_context_does_not_require_another_handoff_form(self):
        for path in (
            "SKILL.md", "references/lifecycle-router.md", "references/superpowers-bridge.md",
            "project-develop/SKILL.md", "project-fix/SKILL.md", "project-finish/SKILL.md",
        ):
            with self.subTest(path=path):
                text = read(path)
                self.assertIn("lifecycle-gates.md#handoff-rules", text)
                self.assertNotIn("or any external bridge, output:", text)
                self.assertNotIn("TDD, or other external bridges, provide:", text)
        rules = section(read("references/lifecycle-gates.md"), "## Handoff rules")
        for phrase in ("same agent", "no form", "only changes", "missing, stale or conflicting"):
            self.assertIn(phrase, rules.lower())

    def test_independent_receiver_can_recover_and_required_formats_survive(self):
        rules = section(read("references/lifecycle-gates.md"), "## Handoff rules")
        for field in (
            "owner", "role", "task ID", "goal", "authorization", "excluded",
            "acceptance", "evidence", "unresolved", "formal submission", "legacy",
        ):
            with self.subTest(field=field):
                self.assertIn(field, rules)
        for path in ("SKILL.md", "project-develop/SKILL.md", "project-fix/SKILL.md"):
            text = read(path)
            for field in ("- active_scope:", "- excluded_scope:", "- verification_notes:"):
                self.assertIn(field, text)

    def test_develop_and_fix_preserve_authority_without_reopening_routine_choices(self):
        for path in ("SKILL.md", "project-develop/SKILL.md", "project-fix/SKILL.md"):
            with self.subTest(path=path):
                self.assertIn("lifecycle-gates.md#execution-authority", read(path))
        rules = section(read("references/lifecycle-gates.md"), "## Execution authority")
        for phrase in (
            "effective_profile=frontier", "design approval", "plan-only", "Manager",
            "dependencies", "independent approval", "unaffected", "Worker",
        ):
            self.assertIn(phrase, rules)
        self.assertNotIn("execute unless the user asks", read("references/change-brief.md"))
        self.assertNotIn("Ask for implementation confirmation unless", read("project-develop/SKILL.md"))
        bridge = read("references/superpowers-bridge.md")
        self.assertNotIn("get confirmation before planning or implementation", bridge)
        self.assertNotIn("executing-plans when a written plan exists", bridge)

    def test_simple_lightweight_answer_does_not_enter_brainstorming(self):
        router = read("SKILL.md")
        no_child_mode = section(router, "## No Child Skill Mode")
        self.assertIn("Do not call an external bridge skill.", no_child_mode)
        self.assertIn(
            "Do not create Change Brief, Bug Brief, Flow Record, handoff, "
            "artifact registry rows, dashboard updates, or code changes.",
            no_child_mode,
        )

        bridge_boundary = section(
            read("references/superpowers-bridge.md"),
            "## Boundary",
        )
        self.assertIn(
            "When PDC selects `lightweight-answer` for a simple answer, lookup, "
            "naming, or wording request, do not invoke brainstorming",
            bridge_boundary,
        )

    def test_substantive_design_discussion_can_bridge_without_code(self):
        router = read("SKILL.md")
        mode_table = section(router, "## Mode / Entry Selection")
        self.assertIn(
            "User says to discuss design and not implement | full-lifecycle | "
            "`project-develop` (requirement-discussion; no code)",
            mode_table,
        )

        lifecycle_router = read("references/lifecycle-router.md")
        self.assertIn(
            "says “先讨论”, “不开发”, “只是设计” | `project-develop` "
            "requirement-discussion",
            lifecycle_router,
        )
        bridge_points = section(
            read("references/superpowers-bridge.md"),
            "## Bridge Points",
        )
        self.assertIn(
            "After Context Recovery Gate and during Work Definition Gate, "
            "naturally use brainstorming",
            bridge_points,
        )

if __name__ == "__main__":
    unittest.main()
