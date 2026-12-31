"""Publish approved content that is due.

python scripts/publish.py           publish what is due now, once
python scripts/publish.py --loop    keep checking (run.py does this while the dashboard is open)
python scripts/publish.py --check   test the connections without sending anything
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import json
import sys
import threading
from datetime import datetime, timedelta, timezone

import channels
import jobs
import performance
from common import DB_PATH, use_utf8, write_json
from formats import newsletter_email
from tracker import Tracker, TrackerError

OUTBOX = DB_PATH.parent / "outbox"
HEARTBEAT = DB_PATH.parent / "publisher.json"
EVERY = 30


def dry_run(channel: str, content_id: str, title: str, body: str, config: dict) -> str:
    """Save exactly what would be sent."""
    OUTBOX.mkdir(parents=True, exist_ok=True)
    if channel == "newsletter":
        path = OUTBOX / f"{content_id}.html"
        path.write_text(newsletter_email(body, config.get("BREVO_SENDER_NAME") or "Agentic Universe (sample)",
                                         config.get("BREVO_SENDER_EMAIL") or "sender@example.com")[1],
                        encoding="utf-8")
    else:
        path = OUTBOX / f"{content_id}.json"
        path.write_text(json.dumps(channels.linkedin_payload(body, "urn:li:person:YOU"), indent=2,
                                   ensure_ascii=False), encoding="utf-8")
    return f"Dry run: nothing was sent. Preview saved to data/outbox/{path.name}"


def publish(tracker: Tracker, content_id: str, config: dict) -> str:
    """Publish one item. The tracker checks the approval before anything can leave."""
    now = tracker.current(content_id)
    channel, title, body = now["channel"], now["title"], now["body"]
    how, reason = channels.route(channel, config)
    attempt = tracker.begin_publish(content_id, title, body)
    url = note = None
    try:
        if how == "live":
            url, note = channels.SENDERS[channel](config, title, body,
                                                  f"{content_id} {now['content_hash'][:12]}")
            outcome = "published"
        elif how == "dry run":
            outcome, note = "dry run", dry_run(channel, content_id, title, body, config)
        else:
            outcome, note = "manual", None
    except channels.Retry as error:
        outcome, note = "retry", str(error)
    except channels.Failed as error:
        outcome, note = "failed", str(error)
    except channels.Unknown as error:
        outcome, note = "unknown", f"{error}. It may have been posted."
    except Exception as error:  # an unexpected fault after a live call may have posted
        outcome = "unknown" if how == "live" else "failed"
        note = f"{type(error).__name__}: {error}"
    status = tracker.finish_publish(attempt, outcome, url, note)
    tracker.log(content_id.rsplit("-", 1)[0], f"publish {channel}", status.lower(), note or url or reason)
    return status


def fill_links(tracker: Tracker, config: dict):
    """Brevo creates a newsletter's public link only after sending it."""
    if channels.missing_brevo(config) or not channels.live(config):
        return
    recent = datetime.now(timezone.utc) - timedelta(days=1)
    for row in tracker.rows():
        if row["Channel"] != "newsletter" or row["Publish status"] != "Published" or row["Published URL"]:
            continue
        asset = tracker.asset(row["Content ID"])
        if datetime.fromisoformat(asset["approved_at"]) < recent:
            continue
        found = channels.find_campaign(config, f"{row['Content ID']} {asset['approved_hash'][:12]}")
        if link := channels.share_link(found):
            tracker.set_published_url(row["Content ID"], link)


def tick(tracker: Tracker) -> int:
    config = channels.settings()
    tracker.recover_stale()
    done = 0
    for content_id in tracker.due():
        try:
            print(f"{content_id}: {publish(tracker, content_id, config)}", flush=True)
            done += 1
        except TrackerError as error:  # refused by the gate, or taken by another publisher
            tracker.log(content_id.rsplit("-", 1)[0], "publish", "blocked", str(error))
    try:
        fill_links(tracker, config)
        performance.collect(tracker, config)
    except (channels.Retry, channels.Failed):
        pass  # links and results are a convenience; try again next time
    return done


def loop(tracker: Tracker, stop: threading.Event):
    while not stop.is_set():
        try:
            tick(tracker)
            performance.automatic(tracker, channels.settings())
        except jobs.JobError:
            pass  # Claude is busy; the review waits
        except Exception as error:  # one bad pass must not end the schedule
            print(f"{type(error).__name__}: {error}", file=sys.stderr, flush=True)
        try:
            write_json(HEARTBEAT, {"at": datetime.now(timezone.utc).isoformat()})
        except OSError:
            pass  # the dashboard was reading it; the next pass writes it again
        stop.wait(EVERY)


def running() -> bool:
    try:
        at = json.loads(HEARTBEAT.read_text(encoding="utf-8"))["at"]
        return datetime.now(timezone.utc) - datetime.fromisoformat(at) < timedelta(seconds=EVERY * 4)
    except (OSError, ValueError, KeyError):
        return False


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--with-parent", action="store_true", help="stop when the program that started this ends")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        config = channels.settings()
        print(f"Mode: {'LIVE' if channels.live(config) else 'dry run'}")
        for name, good, message in channels.check(config):
            print(f"{name}: {'OK' if good else 'not set up' if good is None else 'PROBLEM'} - {message}")
        return
    tracker = Tracker(DB_PATH)
    if not args.loop:
        print(f"{tick(tracker)} item(s) handled")
        return
    stop = threading.Event()
    if args.with_parent:
        def watch():
            sys.stdin.read()  # returns only when the parent ends and the pipe closes
            stop.set()
        threading.Thread(target=watch, daemon=True).start()
    try:
        loop(tracker, stop)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
