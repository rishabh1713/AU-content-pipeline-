"""Run the content engine from a chat: python scripts/chat.py <command> --help

This is a thin layer over tracker.py and publish.py, which hold the approval rules. Posts can be named in
short: C003-linkedin for one post, or C003 for the whole campaign.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import channels
import publish
from common import CAMPAIGNS, DB_PATH, ROOT, read_json, use_utf8
from drafts import check_text
from formats import article_page, linkedin_parts, newsletter_email
from tracker import CHANNELS, Tracker, TrackerError

NAMES = {"linkedin": "LinkedIn", "medium": "Medium", "substack": "Substack", "newsletter": "Newsletter"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FINISHED = ("Published", "Publishing", "Verify manually")
CALENDAR = DB_PATH.parent / "calendar.ics"


def plan() -> dict:
    return read_json(ROOT / "plan.json")


def zone() -> ZoneInfo:
    return ZoneInfo(plan()["timezone"])


def now() -> datetime:
    return datetime.now(timezone.utc)


def when(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value).astimezone(zone()) if value else None


def show_time(value: str | None) -> str:
    return f"{when(value):%a %d %b %Y, %H:%M}" if value else "no date yet"


def find(tracker: Tracker, key: str) -> list[str]:
    """Full content IDs for a short or full name."""
    first, _, last = key.partition("-")
    channel = last.rsplit("-", 1)[-1]
    found = [row["Content ID"] for row in tracker.rows() if row["Content ID"].split("-")[0] == first.upper()
             and (channel not in CHANNELS or row["Channel"] == channel)]
    if not found:
        raise TrackerError(f"Nothing is called {key}. Run: python scripts/chat.py status")
    return sorted(found, key=lambda i: CHANNELS.index(i.rsplit("-", 1)[1]))


def one(tracker: Tracker, key: str) -> str:
    found = find(tracker, key)
    if len(found) != 1:
        raise TrackerError(f"Name one post, such as {key}-linkedin")
    return found[0]


def split(content_id: str) -> tuple:
    campaign, channel = content_id.rsplit("-", 1)
    return CAMPAIGNS / campaign, channel


def short(content_id: str) -> str:
    return f"{content_id.split('-')[0]}-{content_id.rsplit('-', 1)[1]}"


# Dates. A planned date on an unapproved post is only a reservation: the tracker never publishes it.

def next_slot(tracker: Tracker, channel: str) -> datetime:
    day, clock = plan()[channel].split()
    hour, minute = map(int, clock.split(":"))
    slot = now().astimezone(zone()).replace(hour=hour, minute=minute, second=0, microsecond=0)
    taken = {when(row["Scheduled date/time"]) for row in tracker.rows() if row["Channel"] == channel}
    while DAYS[slot.weekday()] != day or slot <= now() or slot in taken:
        slot += timedelta(days=1)
    return slot


def reserve(tracker: Tracker, content_id: str, slot: datetime):
    with tracker._write() as db:
        db.execute("UPDATE assets SET scheduled_at = ? WHERE content_id = ? AND approval_status = 'Pending review'",
                   (slot.astimezone(timezone.utc).isoformat(timespec="seconds"), content_id))


def calendar(tracker: Tracker):
    """A calendar file with a reminder for every post that still has to go out."""
    def clean(text):
        for old, new in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
            text = text.replace(old, new)
        return text

    def fold(line):
        """Calendar lines may hold 75 bytes; longer ones continue after a space."""
        parts, current = [], ""
        for letter in line:
            if len((current + letter).encode()) > 74:
                parts.append(current)
                current = " "
            current += letter
        return "\r\n".join([*parts, current])
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//content-engine//EN"]
    for row in tracker.rows():
        start = when(row["Scheduled date/time"])
        if not start or row["Publish status"] in FINISHED or start < now():
            continue
        start = start.astimezone(timezone.utc)
        note = "" if row["Approval status"] == "Approved" else " (needs your approval)"
        folder, channel = split(row["Content ID"])
        lines += ["BEGIN:VEVENT", f"UID:{row['Content ID']}@content-engine", f"DTSTAMP:{now():%Y%m%dT%H%M%SZ}",
                  f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{start + timedelta(minutes=15):%Y%m%dT%H%M%SZ}",
                  "SUMMARY:" + clean(f"{NAMES[channel]}: {row['Asset title']}{note}"),
                  "DESCRIPTION:" + clean(f"Files to post: campaigns/{folder.name}/ready/{channel}\n"
                                         f"Then tell Claude: {short(row['Content ID'])} is live at <link>"),
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Time to post", "TRIGGER:-PT15M", "END:VALARM",
                  "END:VEVENT"]
    CALENDAR.write_text("\r\n".join(fold(x) for x in [*lines, "END:VCALENDAR"]) + "\r\n", encoding="utf-8", newline="")


# Files to post

def write_ready(tracker: Tracker, content_id: str):
    """Write exactly what gets pasted or sent, from the version in the tracker."""
    folder, channel = split(content_id)
    current = tracker.current(content_id)
    title, body, ready = current["title"], current["body"], folder / "ready" / channel
    if channel == "linkedin":
        post, comment = linkedin_parts(body)
        files = {"post.txt": post, "first-comment.txt": comment}
    elif channel == "newsletter":
        files = {"subject.txt": title, "email.html": newsletter_email(body, "Agentic Universe (sample)", "")[1]}
    else:
        files = {"article.html": article_page(title, body, tables=False)}
    ready.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (ready / name).write_text(text.strip() + "\n", encoding="utf-8", newline="\n")


# Commands

def status(tracker: Tracker, args=None):
    rows = tracker.rows()
    calendar(tracker)
    if not rows:
        print("No posts yet. Ask for some: /create-content <topic, link or file>")
        return
    order = {row["Content ID"]: row["Scheduled date/time"] or "9999" for row in rows}
    print(f"{'Post':<17}{'When':<25}{'Approval':<16}{'Publishing':<22}Title")
    for row in sorted(rows, key=lambda r: (order[r["Content ID"]], r["Content ID"])):
        print(f"{short(row['Content ID']):<17}{show_time(row['Scheduled date/time']):<25}"
              f"{row['Approval status']:<16}{row['Publish status']:<22}{row['Asset title'][:55]}")
    todo = {"Approve or reject": lambda r: r["Approval status"] == "Pending review" and r["Scheduled date/time"],
            "Post by hand": lambda r: r["Publish status"] == "Manual action needed",
            "Look on the platform, it may be live": lambda r: r["Publish status"] == "Verify manually",
            "Failed": lambda r: r["Publish status"] == "Failed",
            "Due now, run publish.py": lambda r: r["Content ID"] in tracker.due()}
    for label, test in todo.items():
        if names := [short(r["Content ID"]) for r in rows if test(r)]:
            print(f"\n{label}: {', '.join(names)}")


def schedule(tracker: Tracker, args):
    for content_id in find(tracker, args.post):
        asset = tracker.asset(content_id)
        if asset["approval_status"] == "Pending review":
            planned = when(asset["scheduled_at"])
            if not planned or planned <= now():
                reserve(tracker, content_id, next_slot(tracker, asset["channel"]))
        write_ready(tracker, content_id)
    status(tracker)


def move(tracker: Tracker, args):
    content_id = one(tracker, args.post)
    try:
        slot = datetime.strptime(args.when, "%Y-%m-%d %H:%M").replace(tzinfo=zone())
    except ValueError:
        raise TrackerError("Write the time like 2027-01-05 09:00") from None
    if slot <= now():
        raise TrackerError("That time has passed")
    asset = tracker.asset(content_id)
    if asset["approval_status"] == "Pending review":
        reserve(tracker, content_id, slot)
    elif asset["publish_status"] == "Scheduled":
        tracker.approve(content_id, asset["approved_by"], slot, asset["approved_hash"])
    else:
        raise TrackerError("Only a waiting or scheduled post can be moved")
    status(tracker)


def approve(tracker: Tracker, args):
    config = channels.settings()
    for content_id in find(tracker, args.post):
        folder, channel = split(content_id)
        asset, current = tracker.asset(content_id), tracker.current(content_id)
        if asset["approval_status"] != "Pending review":
            print(f"{short(content_id)}: skipped, it is {asset['approval_status'].lower()}")
            continue
        final = folder / "final" / f"{channel}.md"
        if final.read_text(encoding="utf-8").strip() != f"# {current['title']}\n\n{current['body']}".strip():
            raise TrackerError(f"{final.name} has unsaved edits. Run: python scripts/chat.py save {args.post}")
        errors = check_text(channel, current["title"], current["body"],
                            read_json(folder / "fact_bank.json")["facts"])["errors"]
        if errors and not args.accept_problems:
            raise TrackerError(f"{short(content_id)} has problems: {'; '.join(errors)}")
        planned = when(asset["scheduled_at"])
        slot = planned if planned and planned > now() else next_slot(tracker, channel)
        write_ready(tracker, content_id)
        tracker.approve(content_id, args.by, slot, current["content_hash"])
        tracker.log(folder.name, f"approve {channel}", "ok", f"version {current['version']} by {args.by} in chat")
        print(f"{short(content_id)}: approved for {slot:%a %d %b %Y, %H:%M}. {channels.route(channel, config)[1]}")
    status(tracker)


def reject(tracker: Tracker, args):
    for content_id in find(tracker, args.post):
        tracker.reject(content_id, args.by, args.reason)
        tracker.log(content_id.rsplit("-", 1)[0], f"reject {content_id.rsplit('-', 1)[1]}", "ok",
                    f"{args.by}: {args.reason}")
    status(tracker)


def save(tracker: Tracker, args):
    """Record an edit made in final/<channel>.md. Any change cancels an approval; the date is kept."""
    content_id = one(tracker, args.post)
    folder, channel = split(content_id)
    title, _, body = (folder / "final" / f"{channel}.md").read_text(encoding="utf-8").partition("\n")
    if not title.startswith("# ") or not body.strip():
        raise TrackerError("The file must start with '# Title' and then the text")
    planned, before = tracker.asset(content_id)["scheduled_at"], tracker.current(content_id)["version"]
    version = tracker.save_version(content_id, title[2:].strip(), body.strip(), args.by)
    if version == before:
        print("Nothing changed")
        return
    if planned:
        reserve(tracker, content_id, datetime.fromisoformat(planned))
    write_ready(tracker, content_id)
    tracker.log(folder.name, f"edit {channel}", "ok", f"version {version} by {args.by}")
    result = check_text(channel, title[2:].strip(), body.strip(), read_json(folder / "fact_bank.json")["facts"])
    print(f"{short(content_id)}: saved as version {version}. It needs approval.")
    for kind in ("errors", "warnings"):
        for item in result[kind]:
            print(f"  {kind[:-1]}: {item}")
    calendar(tracker)


def published(tracker: Tracker, args):
    content_id = one(tracker, args.post)
    asset, current = tracker.asset(content_id), tracker.current(content_id)
    if not args.url.startswith("https://") and (args.url or asset["channel"] != "newsletter"):
        raise TrackerError("Give the full https:// link")
    if asset["publish_status"] == "Scheduled":
        config = channels.settings()
        if channels.route(asset["channel"], config)[0] != "manual":
            raise TrackerError("The engine sends this one itself. Don't post it by hand as well.")
        # The person posted early, so bring the approved post forward and record the hand-over.
        tracker.approve(content_id, asset["approved_by"], now() - timedelta(seconds=1), current["content_hash"])
        publish.publish(tracker, content_id, config)
    tracker.confirm_published(content_id, args.url, args.by)
    tracker.log(content_id.rsplit("-", 1)[0], f"publish {asset['channel']}", "published", args.url or "sent by hand")
    status(tracker)


def missing(tracker: Tracker, args):
    tracker.confirm_not_published(one(tracker, args.post), args.by)
    status(tracker)


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="command")

    def add(name, action, text, *arguments):
        command = commands.add_parser(name, help=text)
        command.set_defaults(action=action)
        for argument, options in arguments:
            command.add_argument(argument, **options)
    post = ("post", {"help": "C003-linkedin, or C003 for all four"})
    by = ("--by", {"required": True, "help": "name of the person who decided"})
    add("status", status, "every post, its date and what needs doing")
    add("schedule", schedule, "give posts their next free dates and write the files to post", post)
    add("move", move, "change a post's date", post, ("when", {"help": "2027-01-05 09:00"}))
    add("save", save, "record an edit made in final/<channel>.md", post, by)
    add("approve", approve, "record a person's approval", post, by, ("--accept-problems", {"action": "store_true"}))
    add("reject", reject, "record a person's rejection", post, by, ("--reason", {"required": True}))
    add("published", published, "record the link of a post that is live (a newsletter needs no link)", post,
        ("url", {"nargs": "?", "default": ""}), by)
    add("not-there", missing, "the person looked, and an uncertain post is not live", post, by)
    args = parser.parse_args()
    try:
        args.action(Tracker(DB_PATH), args)
    except (TrackerError, OSError, json.JSONDecodeError) as error:
        sys.exit(f"STOPPED: {error}")


if __name__ == "__main__":
    main()
