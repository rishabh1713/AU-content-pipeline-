"""Render reviewed drafts and place them in the tracker as 'Pending review'.

A draft with unresolved problems still reaches the person, but is clearly flagged.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse

from check_drafts import check_campaign
from common import DB_PATH, ROOT, campaign_dir, read_json, use_utf8
from drafts import load, render, write_final
from tracker import CHANNELS, Tracker, TrackerError


def flags(folder, channel, result) -> list[str]:
    """Reasons a person should look closely before approving."""
    draft, review_file = folder / "drafts" / f"{channel}.md", folder / "review" / f"{channel}.json"
    notes = list(result["errors"])
    if not review_file.exists():
        return notes + ["Not reviewed by the review agent"]
    if review_file.stat().st_mtime < draft.stat().st_mtime:
        return notes + ["Changed after the agent review"]
    review = read_json(review_file)
    if review.get("verdict") != "pass":
        notes += [i["problem"] for i in review.get("issues", []) if i.get("severity") == "must fix"] \
            or ["The review agent did not pass this draft"]
    return notes


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_id")
    parser.add_argument("--channel", action="append", choices=CHANNELS)
    args = parser.parse_args()
    folder = campaign_dir(args.campaign_id)
    details = read_json(folder / "input.json")
    facts = read_json(folder / "fact_bank.json")["facts"]
    results = check_campaign(folder)
    tracker = Tracker(DB_PATH)
    existing = {row["Content ID"] for row in tracker.rows()}
    failed = False
    for channel in args.channel or CHANNELS:
        content_id = f"{folder.name}-{channel}"
        if content_id in existing and not args.channel:
            now = tracker.current(content_id)
            if now["author"] != "agent" or now["approval_status"] in ("Approved", "Rejected"):
                print(f"{channel}: left alone - a person has already worked on it")
                continue
        try:
            if channel not in results:
                raise TrackerError("no draft")
            header, body = load(folder / "drafts" / f"{channel}.md")
            title, text = render(channel, header, body, facts)
            notes = flags(folder, channel, results[channel])
            path = folder / "final" / f"{channel}.md"
            sources = list(dict.fromkeys(f["url"] for f in facts if f["id"] in results[channel]["facts"]))
            if content_id in existing:
                tracker.save_version(content_id, title, text, "agent")
                tracker.set_sources(content_id, sources)
            else:
                link = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
                tracker.add_asset(folder.name, channel, title, text, link, sources, details["owner"])
            if tracker.current(content_id)["approval_status"] == "Draft":
                tracker.submit_for_review(content_id)
            tracker.set_review_note(content_id, "Flagged: " + "; ".join(notes) if notes else None)
            write_final(folder, channel, title, text)
            print(f"{channel}: pending review" + (f" - FLAGGED: {'; '.join(notes)}" if notes else ""))
        except (TrackerError, KeyError) as error:
            failed = True
            print(f"{channel}: NOT ADDED - {error}")
    thesis = read_json(folder / "strategy.json", {"thesis": None})["thesis"]
    tracker.update_campaign(folder.name, thesis, "In review")
    tracker.log(folder.name, "send to review", "failed" if failed else "ok")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
