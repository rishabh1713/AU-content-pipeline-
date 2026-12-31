"""Start a campaign from a topic, links and/or files. Prints the campaign ID."""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

from common import CAMPAIGNS, DB_PATH, FILE_TYPES, use_utf8, write_json
from fetch_sources import SourceError, check_url
from tracker import DuplicateCampaign, Tracker

DEFAULT_AUDIENCE = ("BFSI leaders, CIOs / CTOs, digital transformation leaders and "
                    "enterprise AI practitioners")


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="")
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--file", action="append", default=[], type=Path)
    parser.add_argument("--audience", default=DEFAULT_AUDIENCE)
    parser.add_argument("--notes", default="")
    parser.add_argument("--owner", default="Content owner")
    parser.add_argument("--allow-duplicate", action="store_true")
    args = parser.parse_args()

    topic = args.topic.strip()
    if not (topic or args.url or args.file):
        sys.exit("Give a topic, a link or a file.")
    for url in args.url:
        try:
            check_url(url)
        except SourceError as error:
            sys.exit(f"Cannot use {url}: {error}")
    for path in args.file:
        if not path.is_file() or path.suffix.lower() not in FILE_TYPES:
            sys.exit(f"Cannot use {path}: need an existing {', '.join(sorted(FILE_TYPES))} file")

    digests = [hashlib.sha256(path.read_bytes()).hexdigest() for path in args.file]
    kinds = [name for name, used in (("topic", topic), ("url", args.url), ("file", args.file)) if used]
    label = topic or (args.url[0] if args.url else args.file[0].stem)
    tracker = Tracker(DB_PATH)
    try:
        campaign_id = tracker.create_campaign(
            label, "+".join(kinds), "\n".join([topic, *sorted(args.url), *sorted(digests)]),
            args.owner, allow_duplicate=args.allow_duplicate)
    except DuplicateCampaign as error:
        sys.exit(f"DUPLICATE {error.campaign_id}: this input already has a campaign. "
                 "Use --allow-duplicate to start another.")

    folder = CAMPAIGNS / campaign_id
    supplied = [{"url": url, "title": "", "publisher": "", "supplied": True} for url in args.url]
    for number, path in enumerate(args.file, 1):
        target = folder / "sources" / "supplied" / f"{number:02d}-{path.name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        supplied.append({"local_file": target.relative_to(folder).as_posix(), "title": path.stem,
                         "publisher": "Supplied by user", "supplied": True})
    write_json(folder / "input.json", {
        "campaign_id": campaign_id, "topic": topic, "input_type": "+".join(kinds),
        "urls": args.url, "files": [path.name for path in args.file],
        "audience": args.audience, "notes": args.notes, "owner": args.owner})
    if supplied:
        write_json(folder / "research" / "supplied.json", {"sources": supplied})
    tracker.log(campaign_id, "intake", "ok", "+".join(kinds))
    print(campaign_id)


if __name__ == "__main__":
    main()
