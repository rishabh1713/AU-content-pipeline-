import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = Path(tempfile.mkdtemp())
os.environ |= {"CONTENT_REVIEWS_DIR": str(FOLDER / "reviews"), "CONTENT_BRAIN": str(FOLDER / "brain"),
               "CONTENT_DB": str(FOLDER / "tracker.db"), "CONTENT_ENV": str(FOLDER / "none.env"),
               "CONTENT_CLAUDE": json.dumps([sys.executable, str(ROOT / "tests" / "fake_claude.py")])}
sys.path.insert(0, str(ROOT / "scripts"))
import channels  # noqa: E402
import jobs  # noqa: E402
import performance as perf  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from tracker import Tracker, TrackerError  # noqa: E402

GOOD = {"impressions": 1000, "reactions": 30, "comments": 5, "reposts": 5}


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.time = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.path = FOLDER / f"{self.id()}.db"
        self.tracker = Tracker(self.path, clock=lambda: self.time)
        perf.BRAIN.mkdir(exist_ok=True)
        for name in ("learnings.md", "CHANGELOG.md"):
            (perf.BRAIN / name).write_text("| a |\n|---|\n", encoding="utf-8")

    def post(self, number, channel="linkedin"):
        campaign = self.tracker.create_campaign(f"T{number}", "topic", f"T{number}", "Me")
        cid = self.tracker.add_asset(campaign, channel, f"Title {number}", "Body text", "x", [], "Me")
        self.tracker.submit_for_review(cid)
        self.tracker.approve(cid, "Me", self.time, self.tracker.current(cid)["content_hash"])
        attempt = self.tracker.begin_publish(cid, f"Title {number}", "Body text")
        self.tracker.finish_publish(attempt, "published", "https://example.com/p")
        return cid

    def posts(self, count=3, days=4):
        ids = [self.post(n) for n in range(count)]
        self.time += timedelta(days=days)
        for cid in ids:
            perf.add_result(self.tracker, cid, GOOD, "Useful")
        return ids

    def report(self, ids, **lesson):
        item = {"channel": "linkedin", "lesson": "Open with | a number", "reason": "r", "evidence": ids} | lesson
        return {"summary": "s", "lessons": [item], "watch": [],
                "posts": [{"content_id": i, "rating": "typical", "why": "w", "improve": "i"} for i in ids]}

    def test_results_are_checked(self):
        cid = self.post(1)
        for bad in ({}, GOOD | {"comments": -1}, GOOD | {"comments": True}, dict.fromkeys(GOOD, 0)):
            with self.assertRaises(TrackerError):
                perf.add_result(self.tracker, cid, bad)
        perf.add_result(self.tracker, cid, GOOD)
        self.assertEqual(perf.measured(self.tracker)[0]["rate_percent"], 4.0)
        self.assertIsNone(perf.rate("linkedin", GOOD | {"impressions": 0}))

    def test_full_loop_changes_the_brain_only_after_approval(self):
        ids = self.posts()
        review = perf.prepare(self.tracker)
        (perf.REVIEWS / review / "report.json").write_text(json.dumps(self.report(ids)), encoding="utf-8")
        self.assertEqual(perf.save(self.tracker, review), 1)
        with self.assertRaises(TrackerError):
            perf.save(self.tracker, review)
        learnings = perf.BRAIN / "learnings.md"
        self.assertNotIn("Open with", learnings.read_text("utf-8"))
        lesson = self.tracker.lessons("proposed")[0]
        with self.assertRaises(TrackerError):
            perf.decide(self.tracker, lesson["id"], True, " ", "x")
        perf.decide(self.tracker, lesson["id"], True, "Asha", "Open with\n| a number")
        self.assertIn("| linkedin | Open with / a number |", learnings.read_text("utf-8"))
        self.assertIn("Asha", (perf.BRAIN / "CHANGELOG.md").read_text("utf-8"))
        with self.assertRaises(TrackerError):
            perf.decide(self.tracker, lesson["id"], True, "Asha", "again")

    def test_rejected_lessons_and_failed_writes_leave_the_brain_alone(self):
        self.tracker.save_review("R-1", self.report(["a", "b", "c"]))
        self.tracker.save_review("R-2", self.report(["a", "b", "c"]))
        first, second = self.tracker.lessons("proposed")
        perf.decide(self.tracker, first["id"], False, "Asha")
        self.assertNotIn("Open", (perf.BRAIN / "learnings.md").read_text("utf-8"))
        (perf.BRAIN / "learnings.md").unlink()
        with self.assertRaises(OSError):
            perf.decide(self.tracker, second["id"], True, "Asha", "x")
        self.assertEqual(len(self.tracker.lessons("proposed")), 1)

    def test_weak_lessons_are_refused(self):
        old = {f"p{n}": {"age_days": 5, "channel": "linkedin"} for n in range(3)}
        ids = list(old)
        self.assertEqual(perf.problems(self.report(ids), old), [])
        cases = [("needs 3", self.report(ids, evidence=ids[:2]), old),
                 ("needs 3", self.report(ids, evidence=[ids[0]] * 3), old),
                 ("unknown or too-early", self.report(ids, evidence=[*ids, "zz"]), old),
                 ("another channel", self.report(ids, channel="medium"), old),
                 ("must be 'too early'", self.report(ids), old | {"p0": {"age_days": 1, "channel": "linkedin"}}),
                 ("exactly once", self.report(ids[:2]), old)]
        for text, report, posts in cases:
            self.assertIn(text, " ".join(perf.problems(report, posts)))

    def test_reviews_come_due_every_three_days_with_new_results(self):
        self.assertFalse(perf.due(self.tracker, {}))
        ids = self.posts()
        self.assertTrue(perf.due(self.tracker, {}))
        self.assertFalse(perf.due(self.tracker, {"PERFORMANCE_REVIEW_DAYS": "0"}))
        self.tracker.save_review("R-1", self.report(ids))
        self.time += timedelta(days=4)
        self.assertFalse(perf.due(self.tracker, {}))
        perf.add_result(self.tracker, ids[0], GOOD)
        self.assertTrue(perf.due(self.tracker, {}))

    def test_brevo_results_are_collected(self):
        cid = self.post(1, "newsletter")
        config = {"PUBLISH_LIVE": "yes", "BREVO_API_KEY": "k", "BREVO_SENDER_EMAIL": "e", "BREVO_LIST_ID": "1"}
        old = channels.find_campaign, channels.campaign_stats
        channels.find_campaign = lambda *_: {"id": 1}
        channels.campaign_stats = lambda *_: {"delivered": 10, "uniqueViews": 6, "uniqueClicks": 2,
                                              "unsubscriptions": None}
        try:
            perf.collect(self.tracker, config)
            perf.collect(self.tracker, config)
        finally:
            channels.find_campaign, channels.campaign_stats = old
        result, = self.tracker.metrics(cid)
        self.assertEqual((result["source"], result["numbers"]["clicks"]), ("Brevo", 2))

    def test_dashboard_entry_and_automatic_review(self):
        self.tracker = Tracker(FOLDER / "tracker.db", clock=lambda: self.time)
        self.time = datetime.now(timezone.utc) - timedelta(days=4)
        cid = self.post("form")
        page = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=30)
        page.session_state["view"] = "Results"
        page.run()
        page.sidebar.radio[0].set_value("Process").run()
        self.assertFalse(page.exception)
        for box, value in zip(page.number_input, GOOD.values()):
            box.set_value(value)
        next(b for b in page.button if b.label == "Save results").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(self.tracker.metrics(cid)[0]["numbers"], GOOD)

        def finish():
            end = time.time() + 40
            while jobs.active() and time.time() < end:
                time.sleep(0.2)
            return jobs.all_jobs()

        self.time = datetime.now(timezone.utc)
        for mode, status in (("unsaved", "failed"), ("ok", "done")):
            os.environ["FAKE_CLAUDE"] = mode
            for job in jobs.all_jobs():
                jobs.job_path(job["id"]).unlink()
            time.sleep(1.1)  # review IDs change every second
            self.time, perf._last_try = datetime.now(timezone.utc), 0
            perf.automatic(self.tracker, {})
            job, = finish()
            self.assertEqual((job["kind"], job["status"]), ("performance", status), job["message"])
        perf._last_try = 0
        perf.automatic(self.tracker, {})
        self.assertEqual(len(finish()), 1)  # nothing new, so no second review
        page.run()
        self.assertFalse(page.exception)
        self.assertIn("Latest review", [h.value for h in page.subheader])

    def test_command_line_reports_problems(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "performance.py"), "save", "../x"],
                              capture_output=True, text=True, env=os.environ)
        self.assertEqual(done.returncode, 1)
        self.assertIn("Unknown review", done.stderr)


if __name__ == "__main__":
    unittest.main()
