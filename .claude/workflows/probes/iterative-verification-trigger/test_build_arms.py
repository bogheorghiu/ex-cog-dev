#!/usr/bin/env python3
"""Each arm must differ from its comparison arm in exactly the one intended thing."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_arms  # noqa: E402

REPO = Path(__file__).resolve().parents[4]
SKILL = f"skills/{build_arms.TARGET}/SKILL.md"


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def changed(a, b):
    return {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}


class Arms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.arms = {k: files(v) for k, v in build_arms.build(REPO, cls.tmp.name).items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_visible_arm_is_the_current_text(self):
        self.assertEqual(self.arms["V"][SKILL], (REPO / "research-toolkit" / SKILL).read_bytes())

    def test_hidden_arm_changes_every_listed_description_and_nothing_else(self):
        listed = {k for k in self.arms["V"]
                  if (k.startswith("skills/") and k.count("/") == 2 and k.endswith("/SKILL.md"))
                  or (k.startswith("commands/") and k.endswith(".md"))}
        self.assertEqual(changed(self.arms["V"], self.arms["H"]), listed)

    def test_hidden_arm_keeps_every_body(self):
        for name in changed(self.arms["V"], self.arms["H"]):
            v, h = (self.arms[a][name].split(b"---\n", 2) for a in "VH")
            self.assertEqual(v[2], h[2], name)

    def test_hidden_description_is_only_the_name(self):
        self.assertIn(b'\ndescription: "iterative-verification"\n', self.arms["H"][SKILL])
        self.assertNotIn(b"Factual accuracy", self.arms["H"][SKILL].split(b"---\n", 2)[1])

    def test_new_text_arm_changes_only_the_target(self):
        # Subset, not equality: once the candidate ships, the live text may equal it.
        self.assertLessEqual(changed(self.arms["V"], self.arms["N"]), {SKILL})
        candidate = (build_arms.HERE / "candidates/description.txt").read_text(encoding="utf-8").strip()
        self.assertIn(f"\ndescription: {json.dumps(candidate)}\n".encode(), self.arms["N"][SKILL])

    def test_cue_arm_changes_only_the_hook(self):
        self.assertEqual(changed(self.arms["H"], self.arms["R"]), {"hooks/hooks.json", "hooks/cue.txt"})
        before, after = (json.loads(self.arms[a]["hooks/hooks.json"])["hooks"] for a in "HR")
        self.assertEqual(after["SessionStart"][:-1], before["SessionStart"])
        self.assertEqual({k: v for k, v in after.items() if k != "SessionStart"},
                         {k: v for k, v in before.items() if k != "SessionStart"})

    def test_competitor_arm_only_adds_the_competitor(self):
        diff = changed(self.arms["V"], self.arms["C"])
        self.assertIn(f"skills/{build_arms.COMPETITOR}/SKILL.md", diff)
        self.assertTrue(all(k.startswith(f"skills/{build_arms.COMPETITOR}/") for k in diff))


if __name__ == "__main__":
    unittest.main()
