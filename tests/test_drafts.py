import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from drafts import NOTICE, check, parse, render, shared_phrases  # noqa: E402
from tracker import Tracker  # noqa: E402

FACTS = [{"id": f"F{n:02d}", "claim": f"{n}0% of firms agree.", "excerpt": f"{n}0% of firms agree",
          "scope": "Global, 2026", "kind": "finding", "publisher": f"Publisher {n}", "title": f"Report {n}",
          "published": "2026-05-01", "url": f"https://example.com/{n}", "source_id": f"S{n:02d}"}
         for n in range(1, 8)]
PLAIN = "Banks test small tools and learn from each result before they add more. "


def linkedin(extra="", filler=20):
    return ("In 2026, [Publisher 1](F01) found 10% agree.\n\n[Publisher 2](F02) reports 20% agree.\n\n"
            + PLAIN * filler + extra + "\n\n#AI #Banking #Risk")


class CheckTest(unittest.TestCase):
    def errors(self, body, channel="linkedin", **header):
        return " / ".join(check(channel, {"title": "A title"} | header, body, FACTS)["errors"])

    def test_good_post_passes(self):
        self.assertEqual(self.errors(linkedin()), "")

    def test_number_needs_its_source_in_the_same_paragraph(self):
        self.assertIn("Number 55", self.errors(linkedin("\n\nAbout 55% of [firms](F01) agree.")))
        self.assertIn("Number 20", self.errors(linkedin("\n\nAbout 20% of firms agree.")))

    def test_invented_sources_are_caught(self):
        self.assertIn("Unknown source: F99", self.errors(linkedin("\n\nSee [this](F99).")))
        self.assertIn("Unknown source: https://made.up/a", self.errors(linkedin("[x](https://made.up/a)")))
        self.assertIn("Bare web address", self.errors(linkedin("\n\nhttps://example.com/1")))

    def test_style_rules(self):
        self.assertIn("Banned phrase: game-changer", self.errors(linkedin("This is a game-changer.")))
        self.assertIn("Agentic Universe", self.errors(linkedin("Agentic Universe helps.")))
        self.assertIn("pattern used 2", self.errors(linkedin(
            "It's not a tool, it's a system. This is not about speed, it's about trust.")))
        self.assertIn("words; should be", self.errors(linkedin(filler=5)))
        self.assertIn("headings", self.errors(linkedin("\n\n## Heading\n")))

    def test_american_spelling_is_a_warning(self):
        result = check("linkedin", {"title": "T"}, linkedin("They organize the right size."), FACTS)
        self.assertEqual(result["warnings"], ["Check for American spelling: organize"])

    def test_newsletter_structure(self):
        found = self.errors("[A](F01)", "newsletter", subject="S" * 60)
        for text in ("Subject is 60", "preview line", "three 'What happened'"):
            self.assertIn(text, found)

    def test_rendered_text_still_passes_after_a_person_edits_it(self):
        _, text = render("linkedin", {"title": "T"}, linkedin(), FACTS)
        self.assertNotIn("](F", text)
        self.assertNotIn("](", text.partition("## First comment")[0])
        self.assertIn("https://example.com/2", text)
        self.assertEqual(self.errors(text.replace("learn from", "study")), "")
        self.assertIn("Number 55", self.errors(text.replace("20%", "55%")))

    def test_repeated_wording_is_found(self):
        line = "a bank that cannot stop an agent should not start one today"
        self.assertEqual(len(shared_phrases(f"First. {line}.", f"Other words. {line}, we think.")), 1)
        self.assertEqual(shared_phrases("one two three", line), [])

    def test_header(self):
        self.assertEqual(parse("---\ntitle: Why: now\n---\nBody"), ({"title": "Why: now"}, "Body"))


class HandoverTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.env = os.environ | {"CONTENT_CAMPAIGNS_DIR": str(root / "c"), "CONTENT_DB": str(root / "t.db")}
        self.id = self.run_script("intake.py", "--topic", "Test").stdout.strip()
        self.dir, self.db = root / "c" / self.id, root / "t.db"
        self.write("fact_bank.json", json.dumps({"facts": FACTS}))
        self.write("strategy.json", json.dumps({"thesis": "Our thesis"}))
        self.write("drafts/linkedin.md", f"---\ntitle: A title\n---\n{linkedin()}")

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args],
                              capture_output=True, text=True, encoding="utf-8", env=self.env)

    def test_drafts_reach_review_and_problems_are_flagged(self):
        args = ("finalise.py", self.id, "--channel", "linkedin")
        self.assertIn("Not reviewed", self.run_script(*args).stdout)
        self.write("review/linkedin.json", json.dumps({"verdict": "pass", "issues": []}))
        done = self.run_script(*args)
        self.assertEqual(done.stdout.strip(), "linkedin: pending review", done.stderr)
        tracker = Tracker(self.db)
        content_id = f"{self.id}-linkedin"
        now = tracker.current(content_id)
        self.assertEqual((now["approval_status"], now["review_note"], now["version"]),
                         ("Pending review", None, 1))
        self.assertIn("https://example.com/1", tracker.rows()[0]["Source links"])

        self.write("drafts/linkedin.md", f"---\ntitle: A title\n---\n{linkedin('More. ')}")
        os.utime(self.dir / "drafts" / "linkedin.md", (2e9, 2e9))
        self.assertIn("Changed after the agent review", self.run_script(*args).stdout)
        self.assertEqual(tracker.current(content_id)["version"], 2)

    def test_missing_draft_is_reported(self):
        done = self.run_script("finalise.py", self.id)
        self.assertEqual(done.returncode, 1)
        self.assertIn("medium: NOT ADDED - no draft", done.stdout)


if __name__ == "__main__":
    unittest.main()
