import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
TEMP = tempfile.TemporaryDirectory()
HOME = Path(TEMP.name)
ENV = os.environ | {"CONTENT_CAMPAIGNS_DIR": str(HOME / "campaigns"), "CONTENT_DB": str(HOME / "t.db"),
                    "CONTENT_ENV": str(HOME / ".env")}
from tracker import CHANNELS, Tracker  # noqa: E402

SAMPLE = "C003-c0bdc8"


def tearDownModule():
    TEMP.cleanup()


class ChatTest(unittest.TestCase):
    def setUp(self):
        for name in ("t.db", "t.db-wal", "t.db-shm", ".env"):
            (HOME / name).unlink(missing_ok=True)
        shutil.rmtree(HOME / "campaigns", ignore_errors=True)
        self.folder = HOME / "campaigns" / "C001-aaaaaa"
        shutil.copytree(ROOT / "campaigns" / SAMPLE, self.folder, ignore=shutil.ignore_patterns("sources", "ready"))
        self.tracker = Tracker(HOME / "t.db")
        with self.tracker._write() as db:
            db.execute("INSERT INTO campaigns (id, topic, input_type, input_ref, input_hash, owner, created_at)"
                       " VALUES ('C001-aaaaaa','T','topic','t','h','O','2026-01-01')")
        for channel in CHANNELS:
            title, _, body = (self.folder / "final" / f"{channel}.md").read_text("utf-8").partition("\n")
            self.tracker.submit_for_review(self.tracker.add_asset(
                "C001-aaaaaa", channel, title[2:], body.strip(), "final", [], "O"))

    def run_script(self, name, *args, ok=True):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], env=ENV, capture_output=True,
                              text=True, encoding="utf-8")
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def chat(self, *args, ok=True):
        return self.run_script("chat.py", *args, ok=ok)

    def asset(self, channel="linkedin"):
        return self.tracker.asset(f"C001-aaaaaa-{channel}")

    def test_schedule_reserves_dates_but_nothing_can_go_out(self):
        self.chat("schedule", "C001")
        for channel in CHANNELS:
            asset = self.asset(channel)
            self.assertGreater(datetime.fromisoformat(asset["scheduled_at"]), datetime.now(timezone.utc))
            self.assertEqual((asset["approval_status"], asset["publish_status"]), ("Pending review", "Not scheduled"))
        self.assertTrue((self.folder / "ready" / "linkedin" / "post.txt").exists())
        self.assertIn("needs your approval", (HOME / "calendar.ics").read_text("utf-8").replace("\r\n ", ""))
        with self.tracker._write() as db:
            db.execute("UPDATE assets SET scheduled_at = '2020-01-01T00:00:00+00:00'")
        self.assertIn("0 item(s)", self.run_script("publish.py"))

    def test_approve_uses_the_planned_date_and_an_edit_cancels_it(self):
        self.chat("schedule", "C001")
        planned = self.asset()["scheduled_at"]
        self.chat("approve", "C001-linkedin", "--by", "Asha")
        self.assertEqual((self.asset()["publish_status"], self.asset()["scheduled_at"], self.asset()["approved_by"]),
                         ("Scheduled", planned, "Asha"))
        final = self.folder / "final" / "linkedin.md"
        final.write_text(final.read_text("utf-8").replace("#BFSI", "#Lending"), "utf-8")
        self.assertIn("version 2", self.chat("save", "C001-linkedin", "--by", "Asha"))
        self.assertEqual((self.asset()["approval_status"], self.asset()["scheduled_at"]), ("Pending review", planned))

    def test_unsaved_edits_and_old_dates(self):
        final = self.folder / "final" / "linkedin.md"
        text = final.read_text("utf-8")
        final.write_text(text + "\nMore", "utf-8")
        self.assertIn("unsaved edits", self.chat("approve", "C001-linkedin", "--by", "A", ok=False))
        final.write_text(text, "utf-8")
        with self.tracker._write() as db:
            db.execute("UPDATE assets SET scheduled_at = '2020-01-01T00:00:00+00:00'")
        self.chat("approve", "C001-linkedin", "--by", "A")
        self.assertGreater(datetime.fromisoformat(self.asset()["scheduled_at"]), datetime.now(timezone.utc))

    def test_move_reject_and_early_manual_post(self):
        self.chat("move", "C001-medium", "2020-01-01 09:00", ok=False)
        later = f"{datetime.now() + timedelta(days=40):%Y-%m-%d} 09:00"
        self.chat("move", "C001-medium", later)
        self.chat("approve", "C001-medium", "--by", "Asha")
        self.chat("move", "C001-medium", later.replace("09:00", "11:30"))
        self.assertEqual(self.asset("medium")["approved_by"], "Asha")
        self.chat("published", "C001-medium", "https://example.com/p", "--by", "Asha")
        self.assertEqual((self.asset("medium")["publish_status"], self.asset("medium")["published_url"]),
                         ("Published", "https://example.com/p"))
        self.chat("published", "C001-substack", "https://example.com/p", "--by", "A", ok=False)  # never approved
        self.chat("reject", "C001-substack", "--by", "A", "--reason", "Too long")
        self.assertEqual(self.asset("substack")["approval_status"], "Rejected")

    def test_newsletter_is_sent_by_hand_without_a_link(self):
        self.chat("published", "C001-newsletter", "--by", "A", ok=False)  # never approved
        self.chat("approve", "C001-newsletter", "--by", "A")
        self.chat("published", "C001-newsletter", "--by", "A")
        self.assertEqual(self.asset("newsletter")["publish_status"], "Published")
        self.chat("approve", "C001-medium", "--by", "A")
        self.assertIn("full https", self.chat("published", "C001-medium", "--by", "A", ok=False))

    def test_a_post_the_engine_sends_is_never_marked_by_hand(self):
        (HOME / ".env").write_text("LINKEDIN_ACCESS_TOKEN=fake\n", encoding="utf-8")
        self.addCleanup((HOME / ".env").unlink)
        self.chat("approve", "C001-linkedin", "--by", "A")
        self.assertIn("sends this one itself",
                      self.chat("published", "C001-linkedin", "https://example.com/p", "--by", "A", ok=False))

    def test_carousel(self):
        self.run_script("cards.py", "C001-aaaaaa")
        out = self.folder / "ready" / "linkedin"
        from pypdf import PdfReader
        self.assertEqual(len(PdfReader(out / "carousel.pdf").pages), len(list(out.glob("slide-*.png"))))
        path = self.folder / "visuals" / "carousel.json"
        data = json.loads(path.read_text("utf-8"))
        data["slides"][4]["text"] = "Costs fell by 73%."
        path.write_text(json.dumps(data), "utf-8")
        self.assertIn("not in the fact bank", self.run_script("cards.py", "C001-aaaaaa", ok=False))
        data["slides"][4]["text"] = "word " * 300
        path.write_text(json.dumps(data), "utf-8")
        self.assertIn("too long", self.run_script("cards.py", "C001-aaaaaa", ok=False))
        self.chat("approve", "C001-linkedin", "--by", "A")
        self.assertIn("approved with its current visuals", self.run_script("cards.py", "C001-aaaaaa", ok=False))


if __name__ == "__main__":
    unittest.main()
