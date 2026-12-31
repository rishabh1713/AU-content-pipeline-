"""Stands in for the claude command in tests: same output format, no AI."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
mode = os.environ.get("FAKE_CLAUDE", "ok")
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({"loggedIn": mode != "signed out"}))
    sys.exit()


def say(**event):
    print(json.dumps(event), flush=True)


prompt = sys.argv[sys.argv.index("-p") + 1].split()
if prompt[0] == "/review-performance":
    folder = Path(os.environ["CONTENT_REVIEWS_DIR"]) / prompt[1]
    ids = [p["content_id"] for p in json.loads((folder / "input.json").read_text("utf-8"))["posts"]]
    (folder / "report.json").write_text(json.dumps({"summary": "S", "lessons": [], "posts": [
        {"content_id": i, "rating": "typical", "why": "w", "improve": "i"} for i in ids]}), "utf-8")
    if mode == "ok":
        subprocess.run([sys.executable, str(ROOT / "scripts" / "performance.py"), "save", prompt[1]], check=True,
                       stdout=subprocess.DEVNULL)
    say(type="result", is_error=False, result="Reviewed")
    sys.exit()
folder = Path(os.environ["CONTENT_CAMPAIGNS_DIR"]) / prompt[1]
say(type="assistant", message={"content": [
    {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "research-evidence"}}]})
if mode == "slow":
    time.sleep(60)
if mode == "ok":
    channels = prompt[2:3] or ["linkedin", "medium", "substack", "newsletter"]
    for channel in channels:
        path = folder / "drafts" / f"{channel}.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"---\ntitle: T\nsubject: T\nsubtitle: S\npreview: P\n---\nDraft {time.time()}",
                        encoding="utf-8")
    (folder / "fact_bank.json").write_text('{"facts": []}', encoding="utf-8")
    only = ["--channel", channels[0]] if len(prompt) > 2 else []
    subprocess.run([sys.executable, str(ROOT / "scripts" / "finalise.py"), prompt[1], *only], check=True,
                   stdout=subprocess.DEVNULL)
if mode == "error":
    say(type="result", is_error=True, result="You've hit your usage limit")
    sys.exit(1)
say(type="result", is_error=False, result="All done")
