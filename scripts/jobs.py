"""Run Claude in the background for the dashboard.

The dashboard calls start(); a separate process runs Claude and records progress in
data/jobs/<job>.json, so closing the browser does not stop the work. Claude gets only the tools
listed below: it can write inside campaigns/ and reviews/ and run the named scripts, and cannot
approve, publish or change the brain.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import CAMPAIGNS, DB_PATH, ROOT, use_utf8
from tracker import CHANNELS, Tracker

JOBS = DB_PATH.parent / "jobs"
REVIEWS = Path(os.environ.get("CONTENT_REVIEWS_DIR", ROOT / "reviews"))
TIME_LIMIT = 90 * 60
SILENT_AFTER = timedelta(seconds=45)
SCRIPTS = ("intake.py", "fetch_sources.py", "verify_claims.py", "check_drafts.py", "finalise.py",
           "cards.py")
# Reading is limited to this project by default, and never includes the keys in .env: agents also read
# web pages, which could try to trick them.
DENIED = ["Read(./.env)", "Read(./data/**)"]
ALLOWED = ["Agent", "WebSearch", "WebFetch", "Edit(./campaigns/**)",
           "Edit(./reviews/**)", "Bash(python scripts/performance.py save *)",
           # Only "schedule": the other chat.py commands approve, reject and record publishing.
           "Bash(python scripts/chat.py schedule *)",
           *(f"Bash(python scripts/{name} *)" for name in SCRIPTS)]
STAGES = (("Input saved", "input.json"), ("Research", "research/evidence.json"),
          ("Facts checked", "fact_bank.json"), ("Strategy", "strategy.json"),
          ("Drafts", "drafts/checks.json"), ("Agent review", "review"))


class JobError(Exception):
    """A job that cannot start."""


def now() -> datetime:
    return datetime.now(timezone.utc)


# Claude

def claude_command() -> list[str] | None:
    if os.environ.get("CONTENT_CLAUDE"):
        return json.loads(os.environ["CONTENT_CLAUDE"])
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    found = shutil.which("claude") or (str(local) if local.is_file() else None)
    return [found] if found else None


def claude_env() -> dict:
    """Use the person's Claude plan: an API key in the environment would bill them separately."""
    skip = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"}
    env = {key: value for key, value in os.environ.items() if key not in skip}
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return env | {"PYTHONIOENCODING": "utf-8", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}


def claude_state() -> str:
    """Return 'ready', 'signed out' or 'missing'."""
    command = claude_command()
    if not command:
        return "missing"
    try:
        done = subprocess.run([*command, "auth", "status"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=30, env=claude_env(),
                              stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "ready" if json.loads(done.stdout).get("loggedIn") else "signed out"
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, AttributeError):
        return "signed out"


# Job records

def job_path(job_id: str) -> Path:
    return JOBS / f"{job_id}.json"


def save(job: dict):
    job["updated_at"] = now().isoformat()
    JOBS.mkdir(parents=True, exist_ok=True)
    path = job_path(job["id"])
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(20):  # Windows refuses to replace a file while someone reads it
        try:
            return temp.replace(path)
        except PermissionError:
            time.sleep(0.05 * (attempt + 1))
    temp.unlink(missing_ok=True)


def load(path: Path) -> dict | None:
    for _ in range(5):
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
            break
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)
        except FileNotFoundError:
            return None
    else:
        return None
    if job["status"] == "running" and now() - datetime.fromisoformat(job["updated_at"]) > SILENT_AFTER:
        job |= {"status": "stopped", "message": "It stopped unexpectedly. You can continue it."}
    return job


def all_jobs() -> list[dict]:
    jobs = [load(path) for path in JOBS.glob("*.json")] if JOBS.exists() else []
    return sorted((j for j in jobs if j), key=lambda j: j["started_at"], reverse=True)


def active() -> dict | None:
    return next((job for job in all_jobs() if job["status"] == "running"), None)


def cancel(job_id: str):
    (JOBS / f"{job_id}.cancel").touch()


def progress(campaign_id: str) -> list[tuple[str, bool]]:
    """Which stages have produced their files."""
    folder = CAMPAIGNS / campaign_id
    done = []
    for label, name in STAGES:
        path = folder / name
        done.append((label, any(path.glob("*.json")) if name == "review" else path.exists()))
    return [*done, ("Ready for you", len(assets(campaign_id)) == len(CHANNELS))]


def assets(campaign_id: str) -> dict[str, int]:
    """Content IDs in the tracker with their current version."""
    tracker = Tracker(DB_PATH)
    ids = [row["Content ID"] for row in tracker.rows()]
    return {i: tracker.current(i)["version"] for i in ids if i.rsplit("-", 1)[0] == campaign_id}


def review_dir(review_id: str) -> Path:
    folder = REVIEWS / review_id
    if not re.fullmatch(r"R-\d{8}-\d{6}", review_id) or not (folder / "input.json").is_file():
        raise JobError(f"Unknown review: {review_id}")
    return folder


# Starting

def start(kind: str, campaign_id: str, channel: str = "", feedback: str = "") -> str:
    if kind == "performance":
        review_dir(campaign_id)
    elif not re.fullmatch(r"C\d{3,}-[0-9a-f]{6}", campaign_id) or not (
            CAMPAIGNS / campaign_id / "input.json").is_file():
        raise JobError(f"Unknown campaign: {campaign_id}")
    if active():
        raise JobError("Claude is already working. Wait for it to finish or stop it first.")
    if kind == "create":
        prompt = f"/create-content {campaign_id}"
    elif kind == "performance":
        prompt = f"/review-performance {campaign_id}"
    elif kind == "revise" and channel in CHANNELS and feedback.strip():
        note = CAMPAIGNS / campaign_id / "feedback" / f"{channel}.md"
        note.parent.mkdir(exist_ok=True)
        note.write_text(feedback.strip() + "\n", encoding="utf-8")
        prompt = f"/revise-content {campaign_id} {channel}"
    else:
        raise JobError("Choose a channel and say what to change")
    if not claude_command():
        raise JobError("Claude Code is not installed")
    moment = now()
    job = {"id": moment.strftime("%Y%m%d-%H%M%S-%f"), "kind": kind, "campaign_id": campaign_id,
           "channel": channel, "prompt": prompt, "status": "running", "message": "Starting Claude",
           "steps": [], "started_at": moment.isoformat(), "finished_at": None,
           "before": assets(campaign_id)}
    save(job)
    options = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == "nt" else {"start_new_session": True})
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), job["id"]], cwd=ROOT,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **options)
    return job["id"]


# Running (separate process)

def describe(event: dict) -> list[str]:
    """Turn one of Claude's output events into short progress lines."""
    if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
        return []
    lines = []
    for block in event.get("message", {}).get("content", []):
        details = block.get("input") or {}
        if block.get("type") == "text" and block["text"].strip():
            lines.append(block["text"].strip()[:500])
        elif block.get("name") in ("Agent", "Task"):
            lines.append(f"Agent started: {details.get('subagent_type', 'helper')}")
        elif block.get("name") == "Bash":
            script = re.search(r"scripts/(\w+)\.py", details.get("command", ""))
            if script:
                lines.append(f"Running {script[1].replace('_', ' ')}")
    return lines


def stop(process: subprocess.Popen):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def missing_result(job: dict) -> str | None:
    """Judge success by what reached the tracker, not by what Claude says."""
    if job["kind"] == "performance":
        saved = {review["id"] for review in Tracker(DB_PATH).reviews()}
        return None if job["campaign_id"] in saved else "The review was not saved"
    after = assets(job["campaign_id"])
    if job["kind"] == "create":
        absent = [c for c in CHANNELS if f"{job['campaign_id']}-{c}" not in after]
        return f"No draft reached review for: {', '.join(absent)}" if absent else None
    content_id = f"{job['campaign_id']}-{job['channel']}"
    changed = after.get(content_id, 0) > job["before"].get(content_id, 0)
    return None if changed else "The draft was not changed"


def run(job_id: str):
    job = load(job_path(job_id))
    if not job or job["status"] != "running":
        raise SystemExit("Nothing to run")
    tracker = Tracker(DB_PATH)
    name = f"{job['kind']} {job['channel']}".strip()
    tracker.log(job["campaign_id"], name, "started", f"job {job_id}")
    status, message = "failed", ""
    try:
        command = [*claude_command(), "-p", job["prompt"], "--output-format", "stream-json",
                   "--verbose", "--permission-mode", "dontAsk", "--setting-sources", "project",
                   "--strict-mcp-config", "--disallowedTools", *DENIED, "--allowedTools", *ALLOWED]
        options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt"
                   else {"start_new_session": True})
        process = subprocess.Popen(command, cwd=ROOT, env=claude_env(), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace", **options)
        lines: queue.Queue = queue.Queue()

        def read():
            for line in process.stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()
        started = saved = time.monotonic()
        result, last_text, cancel_file = None, "", JOBS / f"{job_id}.cancel"
        with open(JOBS / f"{job_id}.log", "w", encoding="utf-8") as raw:
            while True:
                try:
                    line = lines.get(timeout=1)
                except queue.Empty:
                    line = ""
                if line is None:
                    break
                if line:
                    raw.write(line)
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        event, last_text = {}, line.strip() or last_text
                    if not isinstance(event, dict):
                        event = {}
                    if event.get("type") == "result":
                        result = event
                    for text in describe(event):
                        job["steps"].append({"at": now().isoformat(), "text": text})
                        job["message"] = text
                        saved = 0
                if cancel_file.exists() or time.monotonic() - started > TIME_LIMIT:
                    stop(process)
                    status = "cancelled" if cancel_file.exists() else "failed"
                    message = "Stopped by you" if status == "cancelled" else "Took longer than 90 minutes"
                    break
                if time.monotonic() - saved > 5:
                    save(job)
                    saved = time.monotonic()
        if not message:
            code = process.wait()
            said = str((result or {}).get("result") or last_text)[:1500]
            problem = missing_result(job)
            if code or not result or result.get("is_error"):
                message = said or f"Claude stopped with code {code}"
            elif problem:
                message = f"{problem}. Claude said: {said}"
            else:
                status, message = "done", said or "Finished"
    except Exception as error:  # the person must see any failure in the dashboard
        message = f"{type(error).__name__}: {error}"
    job |= {"status": status, "message": message, "finished_at": now().isoformat()}
    save(job)
    (JOBS / f"{job_id}.cancel").unlink(missing_ok=True)
    tracker.log(job["campaign_id"], name, "ok" if status == "done" else status, message[:500])


if __name__ == "__main__":
    use_utf8()
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/jobs.py <job ID> (started by the dashboard)")
    run(sys.argv[1])
