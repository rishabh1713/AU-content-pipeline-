import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import sample  # noqa: E402
from tracker import Tracker  # noqa: E402


class SampleTest(unittest.TestCase):
    def test_a_copy_keeps_history_but_never_publishes_queued_items(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            folder, old = Path(folder), sample.FOLDER
            sample.FOLDER = folder / "sample"
            self.addCleanup(setattr, sample, "FOLDER", old)
            now = datetime.now(timezone.utc)
            first = Tracker(folder / "a.db")
            campaign = first.create_campaign("T", "topic", "T", "Me")
            for channel in ("linkedin", "medium"):
                cid = first.add_asset(campaign, channel, "Title", "Body", "x", [], "Me")
                first.submit_for_review(cid)
                first.approve(cid, "Me", now - timedelta(minutes=1), first.current(cid)["content_hash"])
            first.finish_publish(first.begin_publish(cid, "Title", "Body"), "published", "https://example.com/p")
            sample.save(first)
            second = Tracker(folder / "b.db")
            self.assertEqual(sample.load(second), 2)
            self.assertEqual(second.due(), [])
            self.assertEqual(second.asset(cid)["publish_status"], "Published")
            self.assertEqual(second.asset(f"{campaign}-linkedin")["approval_status"], "Pending review")
            self.assertEqual(sample.load(second), 0)
            self.assertIn("Title", (sample.FOLDER / "tracker.csv").read_text("utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
