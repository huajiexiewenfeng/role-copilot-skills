import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ContextQueryContractTest(unittest.TestCase):
    def test_original_query_workflow_and_read_boundaries_remain(self):
        skill = (ROOT / "project-query/SKILL.md").read_text(encoding="utf-8")
        for text in ("Run the Initialization Gate before resolving child references or wiki targets.",
                     "Search lightweight indexes and directory entrypoints before deep-reading pages.",
                     "Read the smallest relevant set of wiki pages.",
                     "Fall back to original source files only when wiki summaries are insufficient or stale.",
                     "Separate sourced wiki facts from inference.",
                     "Return a concise answer and a Project Context Pack.",
                     "Before reading remote wiki or source, output a cross-project boundary check",
                     "Do not write Change Brief, Bug Brief, Flow Record"):
            self.assertIn(text, skill)

    def test_capture_is_explicit_disabled_by_default_and_failure_preserves_query(self):
        skill = (ROOT / "project-query/SKILL.md").read_text(encoding="utf-8")
        section = skill.split("## Optional Query Capture (S1-B)", 1)[1].split("\n## ", 1)[0]
        for text in ("disabled by default", "does not depend on Python", "explicit retention and state-write authorization",
                     "evidence_state_dir", "trace_dir", "selected evidence", "continue the original query",
                     "does not change the business result", "Project Context Pack", "selected_source_capture_and_storage",
                     "host_received=unknown", "caller_declared", "pdc_query_capture_cli.py"):
            self.assertIn(text, section)

    def test_s0_and_s1a_product_source_hashes_are_unchanged(self):
        expected = {
            "scripts/pdc_context/__init__.py": "d9c6921253ad486e49405a44eeca2e7ea3deae23139cf29cdb8472a7b423716a",
            "scripts/pdc_context/pack.py": "367031e3d1e4c35a6127ddbc6419a9d60f19bee42c3575989bb67f0302295d6f",
            "scripts/pdc_context/records.py": "998362f213492287904e726f72328823146548155f95da94ca0ed2f4b3a0ba17",
            "scripts/pdc_context/evidence.py": "49a7931c8668287d87d653fbff47b1330f978e49ab0a0f59880724aa816ac767",
            "scripts/pdc_context/store.py": "b2fb11a7236fcab3acc32c3ea436cf12417be7f7a5e350c22731cd53b255a4ea",
            "scripts/pdc_context_cli.py": "34136e251cf8a94266f6276fbe7d18f288d66f054c9dbff99f39c492372fa65d",
        }
        for path, digest in expected.items():
            with self.subTest(path=path):
                self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)
