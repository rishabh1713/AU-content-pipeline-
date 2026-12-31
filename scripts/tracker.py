"""Content tracker: one SQLite file holding every asset, version and publish attempt.

The approval gate lives here, so no caller can publish text a person did not approve.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "tracker.db"
CHANNELS = ("linkedin", "medium", "substack", "newsletter")
MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=15)

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, input_type TEXT NOT NULL,
    input_ref TEXT NOT NULL, input_hash TEXT NOT NULL, thesis TEXT,
    status TEXT NOT NULL DEFAULT 'Created', owner TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
    content_id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(id),
    channel TEXT NOT NULL CHECK (channel IN ('linkedin','medium','substack','newsletter')),
    draft_link TEXT NOT NULL, source_links TEXT NOT NULL DEFAULT '[]',
    owner TEXT NOT NULL, created_at TEXT NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    approval_status TEXT NOT NULL DEFAULT 'Draft'
        CHECK (approval_status IN ('Draft','Pending review','Approved','Rejected')),
    approved_hash TEXT, approved_by TEXT, approved_at TEXT, review_note TEXT,
    scheduled_at TEXT, next_attempt_at TEXT,
    publish_status TEXT NOT NULL DEFAULT 'Not scheduled'
        CHECK (publish_status IN ('Not scheduled','Scheduled','Publishing','Published','Failed',
                                  'Manual action needed','Verify manually','Dry run')),
    published_url TEXT, last_error TEXT,
    UNIQUE (campaign_id, channel),
    CHECK (publish_status = 'Not scheduled'
           OR (approval_status = 'Approved' AND approved_hash IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS versions (
    content_id TEXT NOT NULL REFERENCES assets(content_id), version INTEGER NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL, content_hash TEXT NOT NULL,
    author TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (content_id, version)
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY, content_id TEXT NOT NULL REFERENCES assets(content_id),
    content_hash TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
    outcome TEXT NOT NULL DEFAULT 'in progress', url TEXT, error TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_attempt
    ON attempts(content_id) WHERE outcome = 'in progress';
CREATE TABLE IF NOT EXISTS run_logs (
    id INTEGER PRIMARY KEY, campaign_id TEXT, step TEXT NOT NULL, status TEXT NOT NULL,
    detail TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY, content_id TEXT NOT NULL REFERENCES assets(content_id),
    captured_at TEXT NOT NULL, numbers TEXT NOT NULL, comments TEXT, source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, report TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY, review_id TEXT NOT NULL REFERENCES reviews(id), channel TEXT NOT NULL,
    lesson TEXT NOT NULL, reason TEXT NOT NULL, evidence TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','approved','rejected')),
    decided_by TEXT, decided_at TEXT
);
CREATE VIEW IF NOT EXISTS tracker_view AS
SELECT a.content_id AS "Content ID", c.topic AS "Topic / campaign", a.channel AS "Channel",
       v.title AS "Asset title", a.draft_link AS "Draft / asset link",
       a.source_links AS "Source links", a.owner AS "Owner", a.created_at AS "Created date",
       a.approval_status AS "Approval status", a.scheduled_at AS "Scheduled date/time",
       a.publish_status AS "Publish status", a.published_url AS "Published URL",
       (SELECT t.started_at || ' - ' || t.outcome || COALESCE(': ' || t.error, '')
          FROM attempts t WHERE t.content_id = a.content_id ORDER BY t.id DESC LIMIT 1)
           AS "Last attempt / error",
       (SELECT COUNT(*) FROM attempts t WHERE t.content_id = a.content_id) AS "Attempts"
FROM assets a JOIN campaigns c ON c.id = a.campaign_id
JOIN versions v ON v.content_id = a.content_id AND v.version = a.current_version;
"""


class TrackerError(Exception):
    """An action the tracker refuses."""


class DuplicateCampaign(TrackerError):
    def __init__(self, campaign_id: str):
        super().__init__(f"This input already has a campaign: {campaign_id}")
        self.campaign_id = campaign_id


def content_hash(title: str, body: str) -> str:
    text = json.dumps([title.strip(), body.replace("\r\n", "\n").strip()], ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def utc(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise TrackerError("Date/time needs a timezone")
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


class Tracker:
    def __init__(self, path: Path | str = DEFAULT_DB, clock=None):
        self.path = Path(path)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _write(self):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")

    def _now(self) -> str:
        return utc(self.clock())

    @staticmethod
    def _asset(db, content_id):
        row = db.execute("SELECT * FROM assets WHERE content_id = ?", (content_id,)).fetchone()
        if row is None:
            raise TrackerError(f"Unknown content ID: {content_id}")
        return row

    # Creating content

    def create_campaign(self, topic, input_type, input_ref, owner, allow_duplicate=False) -> str:
        digest = hashlib.sha256(" ".join(input_ref.lower().split()).encode()).hexdigest()
        with self._write() as db:
            found = db.execute("SELECT id FROM campaigns WHERE input_hash = ? ORDER BY rowid DESC",
                               (digest,)).fetchone()
            if found and not allow_duplicate:
                raise DuplicateCampaign(found["id"])
            number = db.execute("SELECT COALESCE(MAX(rowid), 0) + 1 FROM campaigns").fetchone()[0]
            campaign_id = f"C{number:03d}-{digest[:6]}"
            db.execute("INSERT INTO campaigns (id, topic, input_type, input_ref, input_hash, owner,"
                       " created_at) VALUES (?,?,?,?,?,?,?)",
                       (campaign_id, topic, input_type, input_ref, digest, owner, self._now()))
        return campaign_id

    def add_asset(self, campaign_id, channel, title, body, draft_link, sources, owner,
                  author="agent") -> str:
        if channel not in CHANNELS:
            raise TrackerError(f"Unknown channel: {channel}")
        content_id = f"{campaign_id}-{channel}"
        with self._write() as db:
            if db.execute("SELECT 1 FROM assets WHERE content_id = ?", (content_id,)).fetchone():
                raise TrackerError(f"{content_id} already exists; save a new version instead")
            db.execute("INSERT INTO assets (content_id, campaign_id, channel, draft_link,"
                       " source_links, owner, created_at) VALUES (?,?,?,?,?,?,?)",
                       (content_id, campaign_id, channel, draft_link, json.dumps(sources), owner,
                        self._now()))
            db.execute("INSERT INTO versions VALUES (?,1,?,?,?,?,?)",
                       (content_id, title, body, content_hash(title, body), author, self._now()))
        return content_id

    def save_version(self, content_id, title, body, author) -> int:
        """Save an edit. Any real change cancels an earlier approval."""
        digest = content_hash(title, body)
        with self._write() as db:
            asset = self._asset(db, content_id)
            if asset["publish_status"] in ("Publishing", "Published", "Verify manually"):
                raise TrackerError(f"Cannot edit while status is {asset['publish_status']}")
            current = db.execute("SELECT content_hash FROM versions WHERE content_id = ? AND"
                                 " version = ?", (content_id, asset["current_version"])).fetchone()
            if current["content_hash"] == digest:
                return asset["current_version"]
            version = asset["current_version"] + 1
            db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?)",
                       (content_id, version, title, body, digest, author, self._now()))
            status = "Draft" if asset["approval_status"] == "Draft" else "Pending review"
            db.execute("UPDATE assets SET current_version = ?, approval_status = ?,"
                       " approved_hash = NULL, approved_by = NULL, approved_at = NULL,"
                       " scheduled_at = NULL, next_attempt_at = NULL, last_error = NULL,"
                       " publish_status = 'Not scheduled' WHERE content_id = ?",
                       (version, status, content_id))
        return version

    def current(self, content_id) -> dict:
        with self._connect() as db:
            row = db.execute("SELECT v.*, a.channel, a.approval_status, a.publish_status,"
                             " a.review_note FROM assets a JOIN versions v ON"
                             " v.content_id = a.content_id AND v.version = a.current_version"
                             " WHERE a.content_id = ?", (content_id,)).fetchone()
        if row is None:
            raise TrackerError(f"Unknown content ID: {content_id}")
        return dict(row)

    def set_sources(self, content_id, sources):
        with self._write() as db:
            self._asset(db, content_id)
            db.execute("UPDATE assets SET source_links = ? WHERE content_id = ?",
                       (json.dumps(sources), content_id))

    def set_review_note(self, content_id, note):
        """Attach a warning for the reviewer. Only while the content awaits review."""
        with self._write() as db:
            if self._asset(db, content_id)["approval_status"] != "Pending review":
                raise TrackerError("Notes can only be added while review is pending")
            db.execute("UPDATE assets SET review_note = ? WHERE content_id = ?", (note, content_id))

    def update_campaign(self, campaign_id, thesis, status):
        with self._write() as db:
            db.execute("UPDATE campaigns SET thesis = ?, status = ? WHERE id = ?",
                       (thesis, status, campaign_id))

    # Reviewing

    def submit_for_review(self, content_id):
        with self._write() as db:
            if self._asset(db, content_id)["approval_status"] != "Draft":
                raise TrackerError("Only a draft can be submitted for review")
            db.execute("UPDATE assets SET approval_status = 'Pending review' WHERE content_id = ?",
                       (content_id,))

    def approve(self, content_id, reviewer, scheduled_at: datetime, seen_hash: str):
        """Approve the exact text the reviewer saw. Also used to re-queue a failed item."""
        if not reviewer.strip():
            raise TrackerError("Approval needs a reviewer name")
        with self._write() as db:
            asset = self._asset(db, content_id)
            retry = asset["publish_status"] in ("Failed", "Dry run", "Scheduled")
            if asset["approval_status"] != "Pending review" and not retry:
                raise TrackerError("Only content pending review can be approved")
            latest = db.execute("SELECT content_hash FROM versions WHERE content_id = ? AND"
                                " version = ?", (content_id, asset["current_version"])).fetchone()
            if latest["content_hash"] != seen_hash:
                raise TrackerError("The draft changed since you opened it; review it again")
            when = utc(scheduled_at)
            db.execute("UPDATE assets SET approval_status = 'Approved', approved_hash = ?,"
                       " approved_by = ?, approved_at = ?, scheduled_at = ?, next_attempt_at = ?,"
                       " publish_status = 'Scheduled', review_note = NULL, last_error = NULL"
                       " WHERE content_id = ?",
                       (seen_hash, reviewer, self._now(), when, when, content_id))

    def reject(self, content_id, reviewer, reason):
        if not reason.strip():
            raise TrackerError("Rejection needs a reason")
        with self._write() as db:
            asset = self._asset(db, content_id)
            if asset["approval_status"] not in ("Pending review", "Approved") or \
                    asset["publish_status"] in ("Publishing", "Published", "Verify manually"):
                raise TrackerError("This content cannot be rejected now")
            db.execute("UPDATE assets SET approval_status = 'Rejected', approved_hash = NULL,"
                       " approved_by = NULL, approved_at = NULL, scheduled_at = NULL,"
                       " next_attempt_at = NULL, publish_status = 'Not scheduled',"
                       " review_note = ? WHERE content_id = ?",
                       (f"{reviewer}: {reason}", content_id))

    # Publishing

    def due(self) -> list[str]:
        with self._connect() as db:
            rows = db.execute("SELECT content_id FROM assets WHERE publish_status = 'Scheduled'"
                              " AND next_attempt_at <= ? ORDER BY next_attempt_at", (self._now(),))
            return [row["content_id"] for row in rows]

    def begin_publish(self, content_id, title, body) -> int:
        """Claim an item for publishing. Refuses unless this exact text is approved and due."""
        with self._write() as db:
            asset = self._asset(db, content_id)
            if asset["approval_status"] != "Approved":
                raise TrackerError("Blocked: not approved")
            if asset["publish_status"] != "Scheduled":
                raise TrackerError(f"Blocked: status is {asset['publish_status']}")
            if asset["next_attempt_at"] > self._now():
                raise TrackerError("Blocked: not due yet")
            digest = content_hash(title, body)
            if digest != asset["approved_hash"]:
                raise TrackerError("Blocked: text differs from the approved version")
            db.execute("UPDATE assets SET publish_status = 'Publishing' WHERE content_id = ?",
                       (content_id,))
            return db.execute("INSERT INTO attempts (content_id, content_hash, started_at)"
                              " VALUES (?,?,?)", (content_id, digest, self._now())).lastrowid

    def finish_publish(self, attempt_id, outcome, url=None, error=None) -> str:
        """Record a result: published, retry, failed, unknown, manual or dry run.

        Use 'unknown' when a post may have gone through; it is never retried automatically.
        """
        states = {"published": "Published", "failed": "Failed", "unknown": "Verify manually",
                  "manual": "Manual action needed", "dry run": "Dry run", "retry": "Scheduled"}
        if outcome not in states:
            raise TrackerError(f"Unknown outcome: {outcome}")
        with self._write() as db:
            attempt = db.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
            if attempt is None or attempt["outcome"] != "in progress":
                raise TrackerError("This attempt is not in progress")
            content_id, status, next_try = attempt["content_id"], states[outcome], None
            if outcome == "retry":
                tries = db.execute("SELECT COUNT(*) FROM attempts t JOIN assets a USING"
                                   " (content_id) WHERE t.content_id = ? AND t.started_at >="
                                   " a.approved_at", (content_id,)).fetchone()[0]
                if tries >= MAX_ATTEMPTS:
                    status = "Failed"
                else:
                    next_try = utc(self.clock() + timedelta(minutes=5 * 2 ** (tries - 1)))
            db.execute("UPDATE attempts SET outcome = ?, url = ?, error = ?, finished_at = ?"
                       " WHERE id = ?", (outcome, url, error, self._now(), attempt_id))
            db.execute("UPDATE assets SET publish_status = ?, published_url = ?, last_error = ?,"
                       " next_attempt_at = ? WHERE content_id = ?",
                       (status, url, error, next_try, content_id))
        return status

    def confirm_published(self, content_id, url, person):
        """A person confirms a manual or uncertain post by giving its public URL.

        A newsletter sent by hand has no public page, so its URL may be empty.
        """
        with self._write() as db:
            asset = self._asset(db, content_id)
            if not (url.startswith(("https://", "http://")) or not url and asset["channel"] == "newsletter"):
                raise TrackerError("Enter the full published URL")
            if asset["publish_status"] not in ("Manual action needed", "Verify manually"):
                raise TrackerError("This content is not waiting for confirmation")
            now = self._now()
            db.execute("INSERT INTO attempts (content_id, content_hash, started_at, finished_at,"
                       " outcome, url) VALUES (?,?,?,?,?,?)",
                       (content_id, asset["approved_hash"], now, now, f"confirmed by {person}", url or None))
            db.execute("UPDATE assets SET publish_status = 'Published', published_url = ?,"
                       " last_error = NULL WHERE content_id = ?", (url or None, content_id))

    def set_published_url(self, content_id, url):
        with self._write() as db:
            if self._asset(db, content_id)["publish_status"] != "Published":
                raise TrackerError("Only published content has a link")
            db.execute("UPDATE assets SET published_url = ? WHERE content_id = ?", (url, content_id))

    def clear_note(self, content_id):
        """A person has done the follow-up noted on a published post."""
        with self._write() as db:
            if self._asset(db, content_id)["publish_status"] != "Published":
                raise TrackerError("Only published content can have its note cleared")
            db.execute("UPDATE assets SET last_error = NULL WHERE content_id = ?", (content_id,))

    def confirm_not_published(self, content_id, person):
        """A person checked the platform and the uncertain post is not there."""
        with self._write() as db:
            if self._asset(db, content_id)["publish_status"] != "Verify manually":
                raise TrackerError("This content is not waiting for verification")
            db.execute("UPDATE assets SET publish_status = 'Failed', last_error = ?"
                       " WHERE content_id = ?", (f"{person} confirmed it was not posted", content_id))

    def recover_stale(self) -> int:
        """A crash mid-publish leaves the result unknown, so ask a person to check."""
        cutoff = utc(self.clock() - STALE_AFTER)
        with self._connect() as db:
            stale = [row["id"] for row in db.execute(
                "SELECT id FROM attempts WHERE outcome = 'in progress' AND started_at < ?", (cutoff,))]
        for attempt_id in stale:
            self.finish_publish(attempt_id, "unknown", error="Publisher stopped before finishing")
        return len(stale)

    # Performance

    def add_metrics(self, content_id, numbers, comments, source):
        with self._write() as db:
            if self._asset(db, content_id)["publish_status"] != "Published":
                raise TrackerError("Only published content has results")
            db.execute("INSERT INTO metrics (content_id, captured_at, numbers, comments, source)"
                       " VALUES (?,?,?,?,?)",
                       (content_id, self._now(), json.dumps(numbers), comments, source))

    def metrics(self, content_id) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT captured_at, numbers, comments, source FROM metrics"
                              " WHERE content_id = ? ORDER BY id", (content_id,))
            return [dict(row) | {"numbers": json.loads(row["numbers"])} for row in rows]

    def save_review(self, review_id, report):
        with self._write() as db:
            if db.execute("SELECT 1 FROM reviews WHERE id = ?", (review_id,)).fetchone():
                raise TrackerError(f"{review_id} is already saved")
            db.execute("INSERT INTO reviews VALUES (?,?,?)",
                       (review_id, self._now(), json.dumps(report, ensure_ascii=False)))
            for item in report.get("lessons", []):
                db.execute("INSERT INTO lessons (review_id, channel, lesson, reason, evidence)"
                           " VALUES (?,?,?,?,?)", (review_id, item["channel"], item["lesson"],
                                                   item["reason"], json.dumps(item["evidence"])))

    def reviews(self) -> list[dict]:
        with self._connect() as db:
            return [dict(row) | {"report": json.loads(row["report"])} for row in
                    db.execute("SELECT * FROM reviews ORDER BY created_at DESC, id DESC")]

    def lessons(self, status=None) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM lessons WHERE (? IS NULL OR status = ?) ORDER BY id",
                              (status, status))
            return [dict(row) | {"evidence": json.loads(row["evidence"])} for row in rows]

    def decide_lesson(self, lesson_id, status, person, text, write):
        """Record a decision once. If write(lesson) fails, the decision is undone."""
        with self._write() as db:
            row = db.execute("SELECT * FROM lessons WHERE id = ? AND status = 'proposed'",
                             (lesson_id,)).fetchone()
            if row is None:
                raise TrackerError("This lesson has already been decided")
            db.execute("UPDATE lessons SET status = ?, decided_by = ?, decided_at = ?,"
                       " lesson = COALESCE(?, lesson) WHERE id = ?",
                       (status, person, self._now(), text, lesson_id))
            write(dict(row) | {"evidence": json.loads(row["evidence"])})

    # Reading

    def rows(self) -> list[dict]:
        with self._connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM tracker_view ORDER BY'
                                                    ' "Created date" DESC, "Content ID"')]

    def attempts(self, content_id) -> list[dict]:
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM attempts WHERE content_id = ? ORDER BY id", (content_id,))]

    def asset(self, content_id) -> dict:
        with self._connect() as db:
            return dict(self._asset(db, content_id))

    def campaigns(self) -> list[dict]:
        with self._connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM campaigns ORDER BY rowid DESC")]

    def versions(self, content_id) -> list[dict]:
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM versions WHERE content_id = ? ORDER BY version DESC", (content_id,))]

    def logs(self, limit=500) -> list[dict]:
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM run_logs ORDER BY id DESC LIMIT ?", (limit,))]

    def log(self, campaign_id, step, status, detail=None):
        with self._write() as db:
            db.execute("INSERT INTO run_logs (campaign_id, step, status, detail, created_at)"
                       " VALUES (?,?,?,?,?)", (campaign_id, step, status, detail, self._now()))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "show"
    if command not in ("init", "show"):
        sys.exit("Usage: python scripts/tracker.py [init|show]")
    tracker = Tracker()
    if command == "init":
        print(f"Tracker ready: {tracker.path}")
    else:
        for row in tracker.rows():
            print(" | ".join(str(row[key]) for key in
                             ("Content ID", "Asset title", "Approval status", "Publish status")))
        if not tracker.rows():
            print("No content yet.")
