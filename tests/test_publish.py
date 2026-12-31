import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import channels  # noqa: E402
import publish  # noqa: E402
from formats import article_page, newsletter_email  # noqa: E402
from tracker import Tracker  # noqa: E402

LIVE = {"PUBLISH_LIVE": "yes", "LINKEDIN_ACCESS_TOKEN": "t", "BREVO_API_KEY": "k",
        "BREVO_SENDER_EMAIL": "a@example.com", "BREVO_LIST_ID": "3"}
POST = "Hello *there* (all).\n\n#AI\n\n## First comment\nSources:\n- [A: B](https://example.com/a)"


class FakeSite(BaseHTTPRequestHandler):
    """Plays both LinkedIn and Brevo over real HTTP."""

    def log_message(self, *_):
        pass

    def answer(self):
        site = self.server
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(size)) if size else None
        path = self.path.split("?")[0]
        site.calls.append((self.command, path, body))
        code, reply, headers = 200, {}, {}
        if path in site.faults:
            fault = site.faults[path]
            if fault == "drop":
                site.campaigns and site.campaigns[-1].update(status="sent")
                self.close_connection = True
                return self.connection.close()
            code, reply = fault, {"message": site.message}
        elif path == "/li/userinfo":
            reply = {"sub": "abc", "name": "Test Person"}
        elif path == "/li/ugcPosts":
            code, headers = 201, {"x-restli-id": "urn:li:share:7"}
        elif path == "/br/contacts/lists/3":
            reply = {"name": "Test list", "uniqueSubscribers": site.contacts}
        elif path == "/br/emailCampaigns" and self.command == "GET":
            reply = {"campaigns": site.campaigns} if site.campaigns else {}
        elif path == "/br/emailCampaigns":
            site.campaigns.append({"id": 9, "name": body["name"], "status": "draft"})
            code, reply = 201, {"id": 9}
        elif path == "/br/emailCampaigns/9/sendNow":
            site.campaigns[-1] |= {"status": "sent", "shareLink": "https://share.example/9"}
            code = 204
        data = b"" if code == 204 else json.dumps(reply).encode()
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = answer


class PublishTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.site = HTTPServer(("127.0.0.1", 0), FakeSite)
        self.site.calls, self.site.campaigns, self.site.faults = [], [], {}
        self.site.contacts, self.site.message = 2, "problem"
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        old = channels.LINKEDIN, channels.BREVO, publish.OUTBOX
        base = f"http://127.0.0.1:{self.site.server_port}"
        channels.LINKEDIN, channels.BREVO = f"{base}/li", f"{base}/br"
        publish.OUTBOX = self.folder / "outbox"

        def restore():
            channels.LINKEDIN, channels.BREVO, publish.OUTBOX = old
        self.addCleanup(restore)
        self.time = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.tracker = Tracker(self.folder / "t.db", clock=lambda: self.time)
        self.campaign = self.tracker.create_campaign("T", "topic", "T", "Me")

    def ready(self, channel, body=POST, when=None):
        content_id = self.tracker.add_asset(self.campaign, channel, "Title", body, "x", [], "Me")
        self.tracker.submit_for_review(content_id)
        self.tracker.approve(content_id, "Me", when or self.time,
                             self.tracker.current(content_id)["content_hash"])
        return content_id

    def posts(self, path):
        return [body for method, where, body in self.site.calls if method == "POST" and where == path]

    def test_linkedin_posts_the_approved_text(self):
        content_id = self.ready("linkedin")
        self.assertEqual(publish.publish(self.tracker, content_id, LIVE), "Published")
        sent, = self.posts("/li/ugcPosts")
        self.assertEqual(sent["author"], "urn:li:person:abc")
        self.assertEqual(sent["specificContent"]["com.linkedin.ugc.ShareContent"]["shareCommentary"]["text"],
                         "Hello *there* (all).\n\n#AI")
        asset = self.tracker.asset(content_id)
        self.assertEqual(asset["published_url"], "https://www.linkedin.com/feed/update/urn:li:share:7/")
        self.assertIn("first comment", asset["last_error"])
        self.tracker.clear_note(content_id)
        self.assertIsNone(self.tracker.asset(content_id)["last_error"])

    def test_newsletter_is_sent_once_and_gets_its_link(self):
        content_id = self.ready("newsletter", "<!-- preview: Pre -->\n\nHi [a](https://example.com/a)")
        self.assertEqual(publish.publish(self.tracker, content_id, LIVE), "Published")
        sent, = self.posts("/br/emailCampaigns")
        self.assertEqual((sent["previewText"], sent["recipients"]), ("Pre", {"listIds": [3]}))
        self.assertIn("{{ unsubscribe }}", sent["htmlContent"])
        self.tracker.clock = lambda: datetime.now(timezone.utc)
        publish.fill_links(self.tracker, LIVE)
        self.assertEqual(self.tracker.asset(content_id)["published_url"], "https://share.example/9")

    def test_nothing_is_sent_without_live_mode(self):
        for config in (LIVE | {"PUBLISH_LIVE": "no"}, LIVE | {"PUBLISH_LIVE": ""}):
            for channel in ("linkedin", "newsletter"):
                self.assertEqual(channels.route(channel, config)[0], "dry run")
        config = LIVE | {"PUBLISH_LIVE": "no"}
        for channel in ("linkedin", "newsletter"):
            self.assertEqual(publish.publish(self.tracker, self.ready(channel), config), "Dry run")
        self.assertEqual(self.site.calls, [])
        self.assertEqual(len(list(publish.OUTBOX.iterdir())), 2)

    def test_manual_channels_wait_for_a_link(self):
        for channel in ("medium", "substack", "linkedin", "newsletter"):
            content_id = self.ready(channel)
            config = {"PUBLISH_LIVE": "yes"}
            self.assertEqual(publish.publish(self.tracker, content_id, config), "Manual action needed")
            if channel != "newsletter":  # only a hand-sent newsletter has no public page
                with self.assertRaises(publish.TrackerError):
                    self.tracker.confirm_published(content_id, "", "Me")
            self.tracker.confirm_published(content_id, "" if channel == "newsletter" else "https://example.com/post", "Me")
            self.assertEqual(self.tracker.asset(content_id)["publish_status"], "Published")
        self.assertEqual(self.site.calls, [])
        self.assertNotIn("{{", newsletter_email("Hi", "S", "")[1])

    def test_unapproved_or_early_content_is_blocked(self):
        content_id = self.tracker.add_asset(self.campaign, "linkedin", "T", POST, "x", [], "Me")
        with self.assertRaises(publish.TrackerError):
            publish.publish(self.tracker, content_id, LIVE)
        later = self.ready("newsletter", when=self.time + timedelta(hours=1))
        self.assertEqual(self.tracker.due(), [])
        with self.assertRaises(publish.TrackerError):
            publish.publish(self.tracker, later, LIVE)
        self.assertEqual(self.site.calls, [])

    def test_failures_are_sorted_by_risk(self):
        cases = (("/li/ugcPosts", 500, "Verify manually"), ("/li/ugcPosts", "drop", "Verify manually"),
                 ("/li/ugcPosts", 429, "Scheduled"), ("/li/ugcPosts", 401, "Failed"),
                 ("/li/userinfo", 500, "Scheduled"), ("/li/userinfo", 401, "Failed"))
        for number, (path, fault, expected) in enumerate(cases):
            self.campaign = self.tracker.create_campaign("T", "topic", f"case {number}", "Me")
            self.site.faults = {path: fault}
            with self.subTest(path=path, fault=fault):
                self.assertEqual(publish.publish(self.tracker, self.ready("linkedin"), LIVE), expected)
        self.site.faults, self.site.message = {"/li/ugcPosts": 422}, "Content is a duplicate"
        self.campaign = self.tracker.create_campaign("T", "topic", "case duplicate", "Me")
        self.assertEqual(publish.publish(self.tracker, self.ready("linkedin"), LIVE), "Verify manually")

    def test_retry_stops_after_three_tries(self):
        content_id = self.ready("linkedin")
        self.site.faults = {"/li/userinfo": 429}
        seen = []
        for _ in range(3):
            seen.append(publish.publish(self.tracker, content_id, LIVE))
            self.time += timedelta(hours=1)
        self.assertEqual(seen, ["Scheduled", "Scheduled", "Failed"])
        self.assertEqual(len(self.tracker.attempts(content_id)), 3)

    def test_newsletter_is_never_sent_twice(self):
        content_id = self.ready("newsletter")
        self.site.faults = {"/br/emailCampaigns/9/sendNow": "drop"}
        self.assertEqual(publish.publish(self.tracker, content_id, LIVE), "Verify manually")
        self.site.faults = {}
        self.tracker.confirm_not_published(content_id, "Me")  # the person was wrong: it did go out
        self.tracker.approve(content_id, "Me", self.time, self.tracker.current(content_id)["content_hash"])
        self.assertEqual(publish.publish(self.tracker, content_id, LIVE), "Published")
        self.assertEqual(len(self.posts("/br/emailCampaigns/9/sendNow")), 1)

    def test_large_or_empty_lists_are_refused(self):
        for number, contacts in enumerate((0, 11)):
            self.site.contacts = contacts
            self.campaign = self.tracker.create_campaign("T", "topic", f"list {number}", "Me")
            self.assertEqual(publish.publish(self.tracker, self.ready("newsletter"), LIVE), "Failed")
        self.assertEqual(self.posts("/br/emailCampaigns"), [])

    def test_connection_check_sends_nothing(self):
        self.assertEqual([good for _, good, _ in channels.check(LIVE)], [True, True])
        self.assertEqual([good for _, good, _ in channels.check({})], [None, None])
        self.site.faults = {"/li/userinfo": 401}
        self.assertFalse(channels.check(LIVE)[0][1])
        self.assertFalse([c for c in self.site.calls if c[0] == "POST"])

    def test_the_publisher_stops_with_its_parent(self):
        env = os.environ | {"CONTENT_DB": str(self.folder / "loop.db"), "CONTENT_ENV": str(self.folder / "none")}
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "publish.py"), "--loop",
                                    "--with-parent"], stdin=subprocess.PIPE, env=env)
        self.addCleanup(process.kill)
        end = time.time() + 20
        while not (self.folder / "publisher.json").exists() and time.time() < end:
            time.sleep(0.1)
        self.assertTrue((self.folder / "publisher.json").exists())
        self.assertIsNone(process.poll())
        process.stdin.close()
        self.assertEqual(process.wait(timeout=20), 0)


class FormatTest(unittest.TestCase):
    def test_tables_become_lists_with_the_same_words(self):
        page = article_page("A <b> & c", "| Step | Who |\n|---|---|\n| Open | Agent |\n| Close | Officer |\n\nEnd",
                            tables=False)
        self.assertNotIn("<table>", page)
        self.assertIn("<strong>Open.</strong> Who: Agent", page)
        self.assertIn("A &lt;b> &amp; c", page)

    def test_raw_html_and_template_code_cannot_run(self):
        self.assertNotIn("<script", newsletter_email("Hi <script>x</script>", "S", "e")[1])
        with self.assertRaises(ValueError):
            newsletter_email("Hi {{ contact.EMAIL }}", "S", "e")


if __name__ == "__main__":
    unittest.main()
