"""Move the tracker between this computer and the repository.

python scripts/sample.py save    write the tracker to sample_data/ (run this before you push)
python scripts/sample.py load    fill an empty tracker from sample_data/ (setup.py does this)

The database itself is not committed. Saving includes the names people entered in the dashboard.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import csv
import json
import sys

from common import DB_PATH, ROOT, use_utf8
from tracker import Tracker

FOLDER = ROOT / "sample_data"
TABLES = ("campaigns", "assets", "versions", "attempts", "run_logs", "metrics", "reviews", "lessons")


def save(tracker: Tracker):
    FOLDER.mkdir(exist_ok=True)
    with tracker._connect() as db:
        tables = {name: [dict(row) for row in db.execute(f"SELECT * FROM {name}")] for name in TABLES}
    (FOLDER / "tracker.json").write_text(json.dumps(tables, ensure_ascii=False, indent=1) + "\n",
                                         encoding="utf-8", newline="\n")
    rows = tracker.rows()
    with open(FOLDER / "tracker.csv", "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, rows[0] if rows else ["Content ID"])
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# Execution log", "", "Written by `python scripts/sample.py save`. Times are UTC.", "",
             "| Time | Campaign | Step | Result | Detail |", "|---|---|---|---|---|"]
    for log in tables["run_logs"]:
        detail = " ".join((log["detail"] or "").replace("|", "/").split())
        lines.append(f"| {log['created_at'][:19].replace('T', ' ')} | {log['campaign_id'] or ''} | {log['step']} "
                     f"| {log['status']} | {detail[:160] + ('…' if len(detail) > 160 else '')} |")
    (FOLDER / "execution-log.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(rows)


def load(tracker: Tracker) -> int:
    """Fill an empty tracker. Anything still queued needs approving again, so a copy never publishes it."""
    source = FOLDER / "tracker.json"
    if tracker.campaigns() or not source.exists():
        return 0
    tables = json.loads(source.read_text(encoding="utf-8"))
    for asset in tables["assets"]:
        if asset["publish_status"] in ("Scheduled", "Publishing"):
            asset |= {"approval_status": "Pending review", "approved_hash": None, "approved_by": None,
                      "approved_at": None, "scheduled_at": None, "next_attempt_at": None,
                      "publish_status": "Not scheduled"}
    for item in tables["attempts"]:
        if item["outcome"] == "in progress":
            item["outcome"] = "not finished"
    with tracker._write() as db:
        for name in TABLES:
            for row in tables[name]:
                db.execute(f"INSERT INTO {name} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                           tuple(row.values()))
    return len(tables["assets"])


if __name__ == "__main__":
    use_utf8()
    if sys.argv[1:] not in (["save"], ["load"]):
        sys.exit(__doc__)
    if sys.argv[1] == "save":
        print(f"{save(Tracker(DB_PATH))} item(s) written to sample_data/. Check them for private names before "
              "you push.")
    else:
        print(f"{load(Tracker(DB_PATH))} sample item(s) loaded")
