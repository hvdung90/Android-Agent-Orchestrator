"""read_section.py: whole sections, never cut by headings inside code blocks."""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import read_section  # noqa: E402

DOC = """# Doc

## Gate E.5 — Test first
five

## Gate E — Design ready
design

### 2) `docs/tasks/{id}/requirements/<task>.md`
before

```markdown
# Requirements
## Goal
```bash
# a comment
```
inside
```
after

### Detail
detail

**Resume rule:** scan first.
1. step

**Other rule:** no.

## 4c. Numbering
last
""".splitlines()


class FindTests(unittest.TestCase):
    def text(self, name, top=False):
        found = read_section.find(DOC, name)
        self.assertIsNotNone(found, name)
        return read_section.text_of(DOC, found, top)

    def test_headings_in_code_blocks_do_not_end_a_section(self):
        text = self.text("requirements/<task>.md")
        self.assertIn("inside", text)
        self.assertIn("after", text)
        self.assertNotIn("detail", text)

    def test_headings_in_code_blocks_are_not_sections(self):
        self.assertIsNone(read_section.find(DOC, "Goal"))

    def test_exact_name_wins_over_longer_heading(self):
        self.assertIn("design", self.text("Gate E"))
        self.assertIn("five", self.text("Gate E.5"))

    def test_number_bold_lead_and_start_of_title(self):
        self.assertIn("after", self.text("2"))
        self.assertIn("last", self.text("4c"))
        self.assertIn("five", self.text("Gate E.5 — Test"))
        rule = self.text("Resume rule")
        self.assertIn("1. step", rule)
        self.assertNotIn("Other rule", rule)

    def test_ambiguous_start_matches_nothing(self):
        self.assertIsNone(read_section.find(DOC, "Gate"))
        self.assertIsNone(read_section.find(["## Stage 2.5 (x)"], "Stage 2"))

    def test_top_leaves_out_sub_headings(self):
        self.assertIn("detail", self.text("Gate E"))
        self.assertNotIn("after", self.text("Gate E", top=True))

    def test_part_of_a_word_does_not_match(self):
        self.assertIsNone(read_section.find(DOC, "Gat"))


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = read_section.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_several_sections_from_any_directory(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(os.path.expanduser("~"))
        code, out, _ = self.run_cli("refs/stage-contracts.md", "Stage 2", "Stage 2.5")
        self.assertEqual(code, 0)
        self.assertIn('stage: "2_requirements"', out)
        self.assertIn('stage: "2.5_decision_gate"', out)
        self.assertNotIn('stage: "3_design"', out)

    def test_list_and_errors(self):
        code, out, _ = self.run_cli("refs/contracts-and-artifacts.md")
        self.assertEqual(code, 0)
        self.assertIn("## Evidence Gate Matrix", out)
        code, out, err = self.run_cli("refs/stage-contracts.md", "Stage 2", "Nope")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Nope", err)
        self.assertEqual(self.run_cli("refs/none.md", "x")[0], 2)


if __name__ == "__main__":
    unittest.main()
