import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ |= {"CONTENT_CAMPAIGNS_DIR": str(Path(FOLDER.name) / "campaigns"),
               "CONTENT_DB": str(Path(FOLDER.name) / "tracker.db"),
               "CONTENT_CLAUDE": json.dumps([sys.executable, str(ROOT / "tests" / "fake_claude.py")])}
sys.path.insert(0, str(ROOT / "scripts"))
import jobs  # noqa: E402
from common import CAMPAIGNS, DB_PATH, write_json  # noqa: E402
from drafts import check_text, render  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from tracker import Tracker  # noqa: E402


def campaign(topic) -> str:
    campaign_id = Tracker(DB_PATH).create_campaign(topic, "topic", topic, "Me")
    write_json(CAMPAIGNS / campaign_id / "input.json", {"topic": topic, "owner": "Me"})
    return campaign_id


def wait(job_id, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        job = jobs.load(jobs.job_path(job_id))
        if job["status"] != "running":
            return job
        time.sleep(0.2)
    raise AssertionError(f"Still running: {job}")


class JobTest(unittest.TestCase):
    def setUp(self):
        os.environ["FAKE_CLAUDE"] = "ok"

    def test_create_then_revise(self):
        campaign_id = campaign("job ok")
        job = wait(jobs.start("create", campaign_id))
        self.assertEqual((job["status"], job["message"]), ("done", "All done"))
        self.assertIn("Agent started: research-evidence", [s["text"] for s in job["steps"]])
        self.assertTrue(jobs.progress(campaign_id)[-1][1])
        job = wait(jobs.start("revise", campaign_id, "medium", "Shorter"))
        self.assertEqual(job["status"], "done")
        self.assertEqual(Tracker(DB_PATH).current(f"{campaign_id}-medium")["version"], 2)

    def test_problems_are_reported(self):
        campaign_id = campaign("job bad")
        for mode, text in (("error", "usage limit"), ("empty", "No draft reached review")):
            os.environ["FAKE_CLAUDE"] = mode
            job = wait(jobs.start("create", campaign_id))
            self.assertEqual(job["status"], "failed")
            self.assertIn(text, job["message"])

    def test_one_at_a_time_and_stop(self):
        os.environ["FAKE_CLAUDE"] = "slow"
        campaign_id = campaign("job slow")
        job_id = jobs.start("create", campaign_id)
        with self.assertRaises(jobs.JobError):
            jobs.start("create", campaign_id)
        jobs.cancel(job_id)
        self.assertEqual(wait(job_id)["status"], "cancelled")

    def test_bad_requests(self):
        for args in (("create", "../x"), ("create", "C999-abcdef"),
                     ("revise", campaign("job args"), "medium", " ")):
            with self.assertRaises(jobs.JobError):
                jobs.start(*args)

    def test_a_silent_job_is_shown_as_stopped(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        path = jobs.job_path("old")
        write_json(path, {"id": "old", "status": "running", "updated_at": old, "started_at": old})
        self.assertEqual(jobs.load(path)["status"], "stopped")
        path.unlink()

    def test_claude_cannot_approve_and_uses_the_plan(self):
        self.assertFalse([t for t in jobs.ALLOWED if t in ("Bash", "Edit", "Write") or "tracker" in t])
        self.assertEqual([t for t in jobs.ALLOWED if "chat" in t], ["Bash(python scripts/chat.py schedule *)"])
        self.assertFalse([t for t in jobs.ALLOWED if "publish" in t])
        os.environ["ANTHROPIC_API_KEY"] = "x"
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY")
        self.assertNotIn("ANTHROPIC_API_KEY", jobs.claude_env())


class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FAKE_CLAUDE"] = "signed out"

    def setUp(self):
        self.id = campaign(f"page {self.id()}")
        self.tracker = Tracker(DB_PATH)
        self.content_id = self.tracker.add_asset(self.id, "linkedin", "Title", "Costs $1 and $2.",
                                                 "final/linkedin.md", [], "Me")
        self.tracker.submit_for_review(self.content_id)

    def page(self, name="Home", post=None, view=None):
        app = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=30)
        if post:
            app.session_state["post"] = post
        if view:
            app.session_state["view"] = view
        app.run()
        app.sidebar.radio(key="page").set_value(name).run()
        self.assertFalse(app.exception, app.exception)
        return app

    @staticmethod
    def button(app, label):
        return next(b for b in app.button if b.label == label)

    def test_every_view_opens(self):
        for view in ("Steps", "Tracker", "Results", "Brand rules", "Log"):
            self.page("Process", view=view)
        self.assertEqual([t.label for t in self.page("How it works").tabs], ["Architecture", "Every step"])

    def test_create_is_off_until_signed_in(self):
        app = self.page()
        self.assertTrue(self.button(app, "Create posts").disabled)
        self.assertIn("not signed in", app.warning[0].value)

    def test_a_card_opens_its_post_and_back_returns(self):
        app = self.page()
        self.button(app, "Open").click().run()
        self.assertEqual(app.session_state["post"], self.content_id)
        self.button(app, "Back").click().run()
        self.assertFalse(app.exception)
        self.button(app, "Create posts")

    def test_text_and_links_are_split_and_a_repeat_is_offered(self):
        os.environ["FAKE_CLAUDE"] = "ok"
        self.addCleanup(os.environ.update, {"FAKE_CLAUDE": "signed out"})
        app = self.page()
        if app.warning:  # the sign-in check is remembered for a few seconds
            self.button(app, "I've signed in").click().run()
        text = "My idea https://example.com/a, https://example.com/b"
        app.text_area[0].set_value(text)
        self.button(app, "Create posts").click().run()
        self.assertFalse(app.exception, app.exception)
        wait(jobs.all_jobs()[0]["id"])
        first = jobs.all_jobs()[0]["campaign_id"]
        saved = json.loads((CAMPAIGNS / first / "input.json").read_text("utf-8"))
        self.assertEqual(saved["topic"], "My idea")
        self.assertEqual(json.dumps(saved).count("https://example.com/"), 2)
        app.run()
        app.text_area[0].set_value(text)
        self.button(app, "Create posts").click().run()
        self.button(app, "Create another set").click().run()
        self.assertFalse(app.exception, app.exception)
        wait(jobs.all_jobs()[0]["id"])
        self.assertNotEqual(jobs.all_jobs()[0]["campaign_id"], first)

    def test_approval_needs_a_name_and_an_accepted_problem_list(self):
        app = self.page(post=self.content_id)
        self.assertTrue(self.button(app, "Approve").disabled)
        next(c for c in app.checkbox if "accept" in c.label).check().run()
        self.button(app, "Approve").click().run()
        self.assertIn("Enter your name", " ".join(e.value for e in app.error))
        app.sidebar.text_input(key="person").set_value("Asha").run()
        self.button(app, "Approve").click().run()
        self.assertFalse(app.exception, app.exception)
        asset = self.tracker.asset(self.content_id)
        self.assertEqual((asset["approval_status"], asset["approved_by"]), ("Approved", "Asha"))

    def test_a_manual_post_is_finished_with_its_link(self):
        now = self.tracker.current(self.content_id)
        self.tracker.approve(self.content_id, "Asha", datetime.now(timezone.utc), now["content_hash"])
        self.tracker.finish_publish(self.tracker.begin_publish(self.content_id, now["title"], now["body"]), "manual")
        app = self.page(post=self.content_id)
        app.text_input(key=f"url-{self.content_id}").set_value("https://example.com/p").run()
        self.button(app, "Mark as published").click().run()
        self.assertEqual(self.tracker.asset(self.content_id)["published_url"], "https://example.com/p")

    def test_the_newsletter_is_read_and_marked_as_sent(self):
        content_id = self.tracker.add_asset(self.id, "newsletter", "Subject", "Hello", "final/newsletter.md", [], "Me")
        self.tracker.submit_for_review(content_id)
        now = self.tracker.current(content_id)
        self.tracker.approve(content_id, "Asha", datetime.now(timezone.utc), now["content_hash"])
        self.tracker.finish_publish(self.tracker.begin_publish(content_id, now["title"], now["body"]), "manual")
        app = self.page(post=content_id)
        self.assertIn("Email", [t.label for t in app.tabs])
        self.button(app, "Mark as sent").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(self.tracker.asset(content_id)["publish_status"], "Published")

    def test_the_carousel_shows_only_when_there_is_one(self):
        self.assertNotIn("Carousel", [t.label for t in self.page(post=self.content_id).tabs])
        folder = CAMPAIGNS / self.id / "ready" / "linkedin"
        folder.mkdir(parents=True)
        for name in ("slide-01.png", "slide-02.png", "carousel.pdf"):
            shutil.copy(ROOT / "campaigns" / "C003-c0bdc8" / "ready" / "linkedin" / name, folder)
        self.assertIn("Carousel", [t.label for t in self.page(post=self.content_id).tabs])
        self.assertIn("2-slide carousel", " ".join(c.value for c in self.page().caption))

    def test_edit_then_reject(self):
        app = self.page(post=self.content_id)
        app.sidebar.text_input(key="person").set_value("Asha").run()
        app.text_area(key=f"body-{self.content_id}-1").set_value("New text").run()
        self.assertTrue(self.button(app, "Approve").disabled)
        self.button(app, "Save edit").click().run()
        now = self.tracker.current(self.content_id)
        self.assertEqual((now["body"], now["author"], now["version"]), ("New text", "Asha", 2))
        self.assertIn("New text", (CAMPAIGNS / self.id / "final" / "linkedin.md").read_text("utf-8"))
        self.button(app, "Reject").click().run()
        self.assertIn("needs a reason", " ".join(e.value for e in app.error))
        app.text_area(key=f"reason-{self.content_id}-2").set_value("Too vague").run()
        self.button(app, "Reject").click().run()
        self.assertEqual(self.tracker.asset(self.content_id)["approval_status"], "Rejected")


class FinishedTextTest(unittest.TestCase):
    def test_finished_text_is_checked_like_the_draft(self):
        for channel, header in (("medium", {"title": "T", "subtitle": "Sub"}),
                                ("newsletter", {"subject": "T", "preview": "Pre"})):
            title, text = render(channel, header, "Some words.", [])
            errors = " ".join(check_text(channel, title, text, [])["errors"])
            for problem in ("subtitle", "preview", "notice", "Agentic"):
                self.assertNotIn(problem, errors)
        self.assertIn("notice is missing", " ".join(check_text("medium", "T", "x", [])["errors"]))


if __name__ == "__main__":
    unittest.main()
