"""Measure published posts and turn repeated patterns into lessons for the shared brain.

python scripts/performance.py save <review ID>    check and store the analyst's report

There is no command to approve a lesson: a person does that in the dashboard.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import channels
import jobs
from common import DB_PATH, ROOT, read_json, use_utf8, write_json
from drafts import words
from tracker import CHANNELS, Tracker, TrackerError

REVIEWS = jobs.REVIEWS
BRAIN = Path(os.environ.get("CONTENT_BRAIN", ROOT / "brain"))
FIELDS = {"linkedin": ("impressions", "reactions", "comments", "reposts"),
          "medium": ("views", "reads", "claps", "responses"),
          "substack": ("views", "likes", "comments", "new subscribers"),
          "newsletter": ("delivered", "opens", "clicks", "unsubscribes")}
RATES = {"linkedin": ("engagement rate", ("reactions", "comments", "reposts"), "impressions"),
         "medium": ("read ratio", ("reads",), "views"),
         "substack": ("engagement rate", ("likes", "comments"), "views"),
         "newsletter": ("click rate", ("clicks",), "delivered")}
RATINGS = ("strong", "typical", "weak", "too early")
MIN_POSTS = 3   # a lesson needs a pattern across at least this many posts
MIN_AGE = 2     # days live before a result counts
_last_try = 0.0


# Results

def rate(channel: str, numbers: dict) -> float | None:
    _, parts, base = RATES[channel]
    return round(100 * sum(numbers[p] for p in parts) / numbers[base], 2) if numbers.get(base) else None


def add_result(tracker: Tracker, content_id: str, numbers: dict, comments: str = "", source: str = "entered by hand"):
    channel = tracker.asset(content_id)["channel"]
    if set(numbers) != set(FIELDS[channel]) or any(type(v) is not int or v < 0 for v in numbers.values()):
        raise TrackerError("Every number must be zero or more")
    if not any(numbers.values()):
        raise TrackerError("Enter at least one number")
    tracker.add_metrics(content_id, numbers, comments.strip(), source)


def measured(tracker: Tracker) -> list[dict]:
    """Published posts with their latest result."""
    posts = []
    for row in tracker.rows():
        if row["Publish status"] != "Published":
            continue
        content_id, history = row["Content ID"], tracker.metrics(row["Content ID"])
        published = next(a["finished_at"] for a in reversed(tracker.attempts(content_id))
                         if a["outcome"] == "published" or a["outcome"].startswith("confirmed"))
        post = {"content_id": content_id, "channel": row["Channel"], "title": row["Asset title"],
                "topic": row["Topic / campaign"], "published_at": published, "history": history}
        if history:
            latest = history[-1]
            post |= {"numbers": latest["numbers"], "captured_at": latest["captured_at"],
                     "age_days": round((datetime.fromisoformat(latest["captured_at"])
                                        - datetime.fromisoformat(published)).total_seconds() / 86400, 1),
                     "rate_name": RATES[row["Channel"]][0],
                     "rate_percent": rate(row["Channel"], latest["numbers"])}
        posts.append(post)
    return posts


def collect(tracker: Tracker, config: dict):
    """Fetch newsletter results from Brevo, at most twice a day."""
    if channels.missing_brevo(config) or not channels.live(config):
        return
    recent = tracker.clock() - timedelta(hours=12)
    for post in measured(tracker):
        if post["channel"] != "newsletter" or (
                post["history"] and datetime.fromisoformat(post["captured_at"]) > recent):
            continue
        asset = tracker.asset(post["content_id"])
        found = channels.find_campaign(config, f"{post['content_id']} {asset['approved_hash'][:12]}")
        if found:
            stats = channels.campaign_stats(config, found["id"])
            numbers = {"delivered": stats["delivered"], "opens": stats["uniqueViews"],
                       "clicks": stats["uniqueClicks"], "unsubscribes": stats["unsubscriptions"]}
            if stats["delivered"]:
                add_result(tracker, post["content_id"], {k: int(v or 0) for k, v in numbers.items()},
                           source="Brevo")


# Reviews

def prepare(tracker: Tracker) -> str:
    """Write everything the analyst needs. Returns the review ID."""
    posts = [p for p in measured(tracker) if p["history"]]
    if not posts:
        raise TrackerError("Add results for at least one published post first")
    review_id = tracker.clock().strftime("R-%Y%m%d-%H%M%S")
    folder = REVIEWS / review_id
    for post in posts:
        now = tracker.current(post["content_id"])
        text = folder / "posts" / f"{post['content_id']}.md"
        text.parent.mkdir(parents=True, exist_ok=True)
        text.write_text(f"# {now['title']}\n\n{now['body']}\n", encoding="utf-8")
        post |= {"words": len(words(now["body"])), "text_file": f"posts/{text.name}"}
    write_json(folder / "input.json", {
        "review_id": review_id, "rules": {"posts_needed_for_a_lesson": MIN_POSTS, "days_live_needed": MIN_AGE},
        "posts": posts, "earlier_lessons": tracker.lessons()})
    return review_id


def problems(report: dict, posts: dict[str, dict]) -> list[str]:
    """Check the report against the results it was based on."""
    found = []
    if not isinstance(report.get("summary"), str) or not report["summary"].strip():
        found.append("summary is missing")
    rated = [p.get("content_id") for p in report.get("posts", [])]
    if sorted(map(str, rated)) != sorted(posts):
        found.append("posts must cover every post in input.json exactly once")
    for item in report.get("posts", []):
        post = posts.get(item.get("content_id"))
        if item.get("rating") not in RATINGS:
            found.append(f"{item.get('content_id')}: rating must be one of {', '.join(RATINGS)}")
        elif post and post["age_days"] < MIN_AGE and item["rating"] != "too early":
            found.append(f"{item['content_id']}: live under {MIN_AGE} days, so it must be 'too early'")
        if not item.get("why") or not item.get("improve"):
            found.append(f"{item.get('content_id')}: why and improve are required")
    for number, lesson in enumerate(report.get("lessons", []), 1):
        name = f"lesson {number}"
        evidence = set(lesson.get("evidence", []))
        if not lesson.get("lesson") or not lesson.get("reason"):
            found.append(f"{name}: lesson and reason are required")
        if lesson.get("channel") not in (*CHANNELS, "all"):
            found.append(f"{name}: unknown channel")
        usable = {i for i in evidence if i in posts and posts[i]["age_days"] >= MIN_AGE}
        if evidence - usable:
            found.append(f"{name}: unknown or too-early evidence: {', '.join(sorted(evidence - usable))}")
        if len(usable) < MIN_POSTS:
            found.append(f"{name}: rests on {len(usable)} posts and needs {MIN_POSTS}; move it to watch")
        if lesson.get("channel") in CHANNELS and any(posts[i]["channel"] != lesson["channel"] for i in usable):
            found.append(f"{name}: evidence comes from another channel")
    return found


def save(tracker: Tracker, review_id: str) -> int:
    folder = jobs.review_dir(review_id)
    posts = {p["content_id"]: p for p in read_json(folder / "input.json")["posts"]}
    report = read_json(folder / "report.json")
    if issues := problems(report, posts):
        raise TrackerError("\n".join(issues))
    tracker.save_review(review_id, report)
    return len(report.get("lessons", []))


def decide(tracker: Tracker, lesson_id: int, approve: bool, person: str, text: str = ""):
    """A person's decision. Only an approved lesson reaches the shared brain."""
    if not person.strip():
        raise TrackerError("Enter your name in the sidebar first")
    if approve and not text.strip():
        raise TrackerError("The lesson can't be empty")

    def clean(value):
        return " ".join(str(value).replace("|", "/").split())

    def write(lesson):
        if not approve:
            return
        day = datetime.now().date().isoformat()
        rows = {"learnings.md": (day, lesson["channel"], text, ", ".join(lesson["evidence"]), person),
                "CHANGELOG.md": (day, f"Lesson added ({lesson['channel']}): {text}", lesson["reason"], person)}
        for name, cells in rows.items():
            path = BRAIN / name
            old = path.read_text(encoding="utf-8").rstrip()
            path.write_text(f"{old}\n| {' | '.join(map(clean, cells))} |\n", encoding="utf-8", newline="\n")

    tracker.decide_lesson(lesson_id, "approved" if approve else "rejected", person.strip(),
                          text.strip() or None, write)
    tracker.log(None, "lesson", "approved" if approve else "rejected", f"{person}: {text or lesson_id}")


# Schedule

def review_days(config: dict) -> int:
    value = config.get("PERFORMANCE_REVIEW_DAYS", "")
    return int(value) if value.isdigit() else 3


def due(tracker: Tracker, config: dict) -> bool:
    """True when enough days have passed and there are new results to look at."""
    days = review_days(config)
    ready = [p for p in measured(tracker) if p["history"] and p["age_days"] >= MIN_AGE]
    if not days or not ready:
        return False
    started = [j["started_at"] for j in jobs.all_jobs() if j["kind"] == "performance"]
    started += [r["created_at"] for r in tracker.reviews()]
    if not started:
        return True
    last = max(map(datetime.fromisoformat, started))
    return tracker.clock() - last >= timedelta(days=days) and any(
        datetime.fromisoformat(p["captured_at"]) > last for p in ready)


def start_review(tracker: Tracker) -> str:
    if jobs.active():
        raise jobs.JobError("Claude is already working. Wait for it to finish or stop it first.")
    return jobs.start("performance", prepare(tracker))


def automatic(tracker: Tracker, config: dict):
    """Called by the publisher. Starts a review when one is due and Claude is signed in."""
    global _last_try
    if not due(tracker, config) or jobs.active() or time.monotonic() - _last_try < 1800 and _last_try:
        return
    _last_try = time.monotonic()
    if jobs.claude_state() == "ready":
        start_review(tracker)


if __name__ == "__main__":
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("action", choices=["save"])
    parser.add_argument("review_id")
    args = parser.parse_args()
    try:
        count = save(Tracker(DB_PATH), args.review_id)
    except (TrackerError, jobs.JobError) as error:
        sys.exit(f"NOT SAVED:\n{error}")
    print(f"Saved. {count} lesson(s) wait for a person's decision.")
