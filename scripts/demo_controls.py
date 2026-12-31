"""Show the safety controls working: python scripts/demo_controls.py

Uses a temporary tracker and an address on this computer where nothing answers, so nothing can be sent
and your own data is not touched.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import channels
import publish
from common import use_utf8
from tracker import Tracker, TrackerError

LIVE = {"PUBLISH_LIVE": "yes", "LINKEDIN_ACCESS_TOKEN": "demo"}


def main():
    use_utf8()
    channels.LINKEDIN = "http://127.0.0.1:9"
    clock = [datetime.now(timezone.utc)]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        tracker = Tracker(Path(folder) / "demo.db", clock=lambda: clock[0])
        campaign = tracker.create_campaign("Demo", "topic", "Demo", "Demo owner")

        def draft(channel):
            content_id = tracker.add_asset(campaign, channel, "Demo", "First text", "demo", [], "Demo owner")
            tracker.submit_for_review(content_id)
            return content_id

        def approve(content_id):
            tracker.approve(content_id, "Demo reviewer", clock[0], tracker.current(content_id)["content_hash"])

        def blocked(content_id):
            try:
                publish.publish(tracker, content_id, LIVE)
            except TrackerError as error:
                return str(error)
            raise SystemExit("The safety check did not work")

        post, article, essay = draft("linkedin"), draft("medium"), draft("substack")
        print(f"1. Publish without approval\n   {blocked(post)}")
        tracker.reject(article, "Demo reviewer", "The opening is too general")
        print(f"2. Reject a draft, then try to publish it\n   {blocked(article)}")
        approve(essay)
        tracker.save_version(essay, "Demo", "Edited text", "Demo editor")
        print(f"3. Edit after approval, then try to publish\n   {blocked(essay)}")
        approve(post)
        print("4. LinkedIn can't be reached: three tries, then it stops")
        for number in range(1, 4):
            status = publish.publish(tracker, post, LIVE)
            print(f"   Try {number}: {status}. {tracker.asset(post)['last_error']}")
            clock[0] += timedelta(hours=1)
        print(f"   After the last try: {blocked(post)}")


if __name__ == "__main__":
    main()
