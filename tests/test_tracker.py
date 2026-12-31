import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from tracker import DuplicateCampaign, Tracker, TrackerError, content_hash  # noqa: E402

FIELDS = ["Content ID", "Topic / campaign", "Channel", "Asset title", "Draft / asset link",
          "Source links", "Owner", "Created date", "Approval status", "Scheduled date/time",
          "Publish status", "Published URL", "Last attempt / error"]


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.t = Tracker(Path(self.folder.name) / "t.db", clock=lambda: self.now)
        self.campaign = self.t.create_campaign("Topic", "topic", "Why agents?", "Owner")
        self.id = self.t.add_asset(self.campaign, "linkedin", "Title", "Body", "d.md",
                                   ["https://example.com"], "Owner")

    def approve(self):
        if self.t.current(self.id)["approval_status"] == "Draft":
            self.t.submit_for_review(self.id)
        self.t.approve(self.id, "Reviewer", self.now, content_hash("Title", "Body"))

    def status(self):
        return self.t.current(self.id)["publish_status"]

    def test_view_has_all_required_fields(self):
        self.assertEqual(list(self.t.rows()[0])[:13], FIELDS)

    def test_unapproved_content_cannot_publish(self):
        with self.assertRaisesRegex(TrackerError, "not approved"):
            self.t.begin_publish(self.id, "Title", "Body")
        self.t.submit_for_review(self.id)
        with self.assertRaisesRegex(TrackerError, "not approved"):
            self.t.begin_publish(self.id, "Title", "Body")

    def test_database_itself_rejects_unapproved_publishing(self):
        db = sqlite3.connect(self.t.path)
        self.addCleanup(db.close)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE assets SET publish_status = 'Published'")

    def test_changed_title_or_body_is_blocked(self):
        self.approve()
        for title, body in (("Title", "Changed"), ("Changed", "Body")):
            with self.assertRaisesRegex(TrackerError, "differs"):
                self.t.begin_publish(self.id, title, body)

    def test_edit_cancels_approval_but_identical_save_does_not(self):
        self.approve()
        self.t.save_version(self.id, "Title", "Body", "Owner")
        self.assertEqual(self.status(), "Scheduled")
        self.t.save_version(self.id, "Title", "New", "Owner")
        self.assertEqual(self.t.current(self.id)["approval_status"], "Pending review")
        self.assertEqual(self.t.due(), [])

    def test_reviewer_cannot_approve_text_they_did_not_see(self):
        self.t.submit_for_review(self.id)
        self.t.save_version(self.id, "Title", "New", "Agent")
        with self.assertRaisesRegex(TrackerError, "changed"):
            self.t.approve(self.id, "Reviewer", self.now, content_hash("Title", "Body"))

    def test_reject_blocks_publishing_and_keeps_reason(self):
        self.approve()
        self.t.reject(self.id, "Reviewer", "Too generic")
        self.assertIn("Too generic", self.t.current(self.id)["review_note"])
        with self.assertRaises(TrackerError):
            self.t.begin_publish(self.id, "Title", "Body")

    def test_schedule_is_respected_across_timezones(self):
        self.t.submit_for_review(self.id)
        ist = timezone(timedelta(hours=5, minutes=30))
        self.t.approve(self.id, "R", datetime(2027, 1, 1, 6, tzinfo=ist),
                       content_hash("Title", "Body"))
        with self.assertRaisesRegex(TrackerError, "not due"):
            self.t.begin_publish(self.id, "Title", "Body")
        self.now += timedelta(minutes=30)
        self.assertEqual(self.t.due(), [self.id])

    def test_only_one_of_many_workers_can_publish(self):
        self.approve()

        def work(_):
            try:
                return self.t.begin_publish(self.id, "Title", "Body")
            except TrackerError:
                return None
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(work, range(8))), 1)

    def test_published_content_cannot_publish_again(self):
        self.approve()
        attempt = self.t.begin_publish(self.id, "Title", "Body")
        self.t.finish_publish(attempt, "published", url="https://example.com/post")
        with self.assertRaises(TrackerError):
            self.t.begin_publish(self.id, "Title", "Body")
        with self.assertRaises(TrackerError):
            self.approve()

    def test_retries_wait_then_stop_after_three(self):
        self.approve()
        for expected in ("Scheduled", "Scheduled", "Failed"):
            attempt = self.t.begin_publish(self.id, "Title", "Body")
            self.assertEqual(self.t.finish_publish(attempt, "retry", error="429"), expected)
            self.assertEqual(self.t.due(), [])
            self.now += timedelta(hours=1)
        self.assertEqual(len(self.t.attempts(self.id)), 3)
        self.approve()
        attempt = self.t.begin_publish(self.id, "Title", "Body")
        self.assertEqual(self.t.finish_publish(attempt, "retry", error="429"), "Scheduled")

    def test_crash_needs_a_person_and_is_not_retried(self):
        self.approve()
        self.t.begin_publish(self.id, "Title", "Body")
        self.assertEqual(self.t.recover_stale(), 0)
        self.now += timedelta(hours=1)
        self.assertEqual(self.t.recover_stale(), 1)
        self.assertEqual(self.status(), "Verify manually")
        self.assertEqual(self.t.due(), [])
        self.t.confirm_not_published(self.id, "Owner")
        self.assertEqual(self.status(), "Failed")

    def test_manual_handoff_ends_with_a_url(self):
        self.approve()
        attempt = self.t.begin_publish(self.id, "Title", "Body")
        self.t.finish_publish(attempt, "manual")
        with self.assertRaises(TrackerError):
            self.t.confirm_published(self.id, "done", "Owner")
        self.t.confirm_published(self.id, "https://example.com/p", "Owner")
        self.assertEqual(self.t.rows()[0]["Published URL"], "https://example.com/p")

    def test_dry_run_is_never_shown_as_published(self):
        self.approve()
        self.t.finish_publish(self.t.begin_publish(self.id, "Title", "Body"), "dry run")
        self.assertEqual(self.status(), "Dry run")

    def test_duplicates_are_refused(self):
        with self.assertRaises(DuplicateCampaign):
            self.t.create_campaign("Topic", "topic", "  why   AGENTS? ", "Owner")
        with self.assertRaises(TrackerError):
            self.t.add_asset(self.campaign, "linkedin", "T", "B", "d.md", [], "Owner")
        self.assertNotEqual(self.campaign, self.t.create_campaign(
            "Topic", "topic", "Why agents?", "Owner", allow_duplicate=True))


if __name__ == "__main__":
    unittest.main()
