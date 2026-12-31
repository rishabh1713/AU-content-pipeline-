"""Content engine dashboard. Start it with: python run.py

Everything here is a person's action. Claude has no access to approving or publishing.
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import channels  # noqa: E402
import jobs  # noqa: E402
import performance  # noqa: E402
import publish  # noqa: E402
from common import CAMPAIGNS, DB_PATH, FILE_TYPES  # noqa: E402
from drafts import LINK, check_text, write_final  # noqa: E402
from formats import article_page, linkedin_parts, newsletter_email  # noqa: E402
from intake import DEFAULT_AUDIENCE  # noqa: E402
from tracker import CHANNELS, Tracker, TrackerError  # noqa: E402

NAMES = {"linkedin": "LinkedIn", "medium": "Medium", "substack": "Substack", "newsletter": "Newsletter"}
PAGES = {"Home": ":material/home: Home", "Process": ":material/account_tree: Process",
         "How it works": ":material/schema: How it works"}
VIEWS = ["Steps", "Tracker", "Results", "Brand rules", "Log"]
COLOURS = {"Needs review": "orange", "Approved": "green", "Scheduled": "violet", "Rejected": "red",
           "Published": "green", "Failed": "red", "Check if it went out": "red", "Post by hand": "orange",
           "Dry run done": "violet", "done": "green", "failed": "red", "stopped": "red", "running": "violet",
           "pass": "green", "revise": "red", "strong": "green", "weak": "red", "typical": "violet"}
SHORT = {"Pending review": "Needs review", "Manual action needed": "Post by hand", "Dry run": "Dry run done",
         "Verify manually": "Check if it went out"}
LOGIN = ('& "$env:USERPROFILE\\.local\\bin\\claude.exe" auth login --claudeai'
         if sys.platform == "win32" else "claude auth login --claudeai")
URL = re.compile(r"https?://\S+")


# Helpers

def data(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}


def local(moment: str | None) -> str:
    return datetime.fromisoformat(moment).astimezone().strftime("%d %b %Y, %H:%M") if moment else ""


def badge(status: str) -> str:
    return f":{COLOURS.get(status, 'gray')}-badge[{status}]"


def safe(text: str) -> str:
    """Stop Markdown treating dollar amounts as maths."""
    return text.replace("$", r"\$")


def finish(message: str):
    st.session_state["flash"] = message
    st.rerun()


def attempt(action, message: str):
    """Do something in the tracker, and explain a refusal instead of crashing."""
    try:
        action()
    except (TrackerError, jobs.JobError, OSError) as error:
        st.error(str(error))
    else:
        finish(message)


def person() -> str:
    return st.session_state.get("person", "").strip()


def need_name():
    if not person():
        raise TrackerError("Enter your name in the side panel first")


def state(asset: dict) -> str:
    """One status for the card: where the post is on its way out."""
    if asset["approval_status"] != "Approved":
        return SHORT.get(asset["approval_status"], asset["approval_status"])
    status = asset["publish_status"]
    return "Approved" if status == "Not scheduled" else SHORT.get(status, status)


def open_post(content_id: str | None):
    st.session_state["post"] = content_id


def busy() -> bool:
    return bool(jobs.active())


@st.cache_data(ttl=20, show_spinner="Checking Claude Code")
def claude_state() -> str:
    return jobs.claude_state()


def claude_ready() -> bool:
    state = claude_state()
    if state == "missing":
        st.warning("Claude Code is not installed, so new content can't be created. Reviewing and "
                   "tracking still work. See the [install guide](https://code.claude.com/docs/en/setup).")
    elif state == "signed out":
        st.warning("Claude Code is not signed in, so it can't create or rewrite content yet. "
                   "Run this in a terminal and choose your Claude subscription:")
        st.code(LOGIN, language="powershell" if sys.platform == "win32" else "bash")
        if st.button("I've signed in"):
            claude_state.clear()
            st.rerun()
    return state == "ready"


@st.fragment(run_every=3)
def job_panel():
    """Live progress. Reruns the whole page when a job ends or the publisher changes a post."""
    statuses = [(r["Content ID"], r["Publish status"]) for r in Tracker(DB_PATH).rows()]
    before = st.session_state.get("statuses", statuses)
    st.session_state["statuses"] = statuses
    if statuses != before:
        st.rerun(scope="app")
    job = jobs.active()
    if not job:
        if st.session_state.pop("watching", None):
            claude_state.clear()
            st.rerun(scope="app")
        return
    st.session_state["watching"] = job["id"]
    what = {"create": "Writing your posts", "performance": "Reviewing results"}.get(
        job["kind"]) or f"Rewriting {NAMES[job['channel']]}"
    minutes = int((jobs.now() - datetime.fromisoformat(job["started_at"])).total_seconds() // 60)
    with st.container(key="card-dark-job"):
        left, right = st.columns([6, 1], vertical_alignment="center")
        step = ""
        if job["kind"] == "create":
            done = jobs.progress(job["campaign_id"])
            waiting = [label for label, finished in done if not finished]
            step = f" · step {len(done) - len(waiting) + 1} of {len(done)}: {waiting[0].lower()}" if waiting else ""
        left.markdown(f"**{what}** · {minutes} min{step}")
        if right.button("Stop", key="stop-job", width="stretch"):
            jobs.cancel(job["id"])


def last_problem():
    done = [j for j in jobs.all_jobs() if j["status"] != "running"]
    if done and not jobs.active() and done[0]["status"] in ("failed", "stopped") and \
            st.session_state.get("seen-job") != done[0]["id"]:
        left, right = st.columns([6, 1], vertical_alignment="center")
        left.error(f"The last run did not finish. {safe(done[0]['message'])}")
        if right.button("Dismiss"):
            st.session_state["seen-job"] = done[0]["id"]
            st.rerun()


# Home

def home(tracker: Tracker):
    if st.session_state.get("post"):
        return show_post(tracker, st.session_state["post"])
    new_content(tracker)
    show_posts(tracker)


def new_content(tracker: Tracker):
    st.title("What should we *write about?*", anchor=False)
    ready = claude_ready()
    with st.form("new", border=False), st.container(key="card-input"):
        left, right = st.columns([3, 2], gap="medium")
        text = left.text_area("Topic or links", height=132, placeholder="Type a topic, or paste links")
        files = right.file_uploader("Files", type=[t.strip(".") for t in sorted(FILE_TYPES)],
                                    accept_multiple_files=True)
        row = st.container(horizontal=True, vertical_alignment="center")
        go = row.form_submit_button("Create posts", type="primary", disabled=not ready or busy())
        with row.popover("Options", type="tertiary"):
            audience = st.text_area("Audience", DEFAULT_AUDIENCE, height=80)
            notes = st.text_area("Notes for the writers", height=80)
    if go:
        start(text, files, audience, notes)
    elif repeat := st.session_state.get("repeat"):
        with st.container(key="card-repeat", horizontal=True, vertical_alignment="center"):
            st.write("You already have posts on this.")
            if st.button("Create another set", disabled=not ready or busy()):
                start(*repeat, again=True)


def start(text: str, files: list, audience: str, notes: str, again: bool = False):
    """Save the input and start Claude. A repeated input is offered again instead of refused outright."""
    links = [url.rstrip(".,;)") for url in URL.findall(text)]
    topic = URL.sub("", text).strip()
    st.session_state.pop("repeat", None)
    if not (topic or links or files):
        st.error("Add a topic, a link or a file first.")
        return
    with tempfile.TemporaryDirectory() as folder:
        # The = form keeps text that starts with a dash from being read as an option.
        command = [f"--topic={topic}", f"--audience={audience}", f"--notes={notes}",
                   f"--owner={person() or 'Content owner'}", *(f"--url={u}" for u in links)]
        for number, item in enumerate(files):
            path = Path(folder) / str(number) / Path(item.name).name
            path.parent.mkdir()
            path.write_bytes(item.getvalue())
            command.append(f"--file={path}")
        command += ["--allow-duplicate"] if again else []
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "intake.py"), *command],
                              capture_output=True, text=True, encoding="utf-8")
    if done.returncode and done.stderr.startswith("DUPLICATE"):
        st.session_state["repeat"] = (text, files, audience, notes)
        st.rerun()
    elif done.returncode:
        st.error(done.stderr.strip()[-500:])
    else:
        attempt(lambda: jobs.start("create", done.stdout.strip()), "Started")


def pick(tracker: Tracker, campaigns: list[dict], key: str) -> str:
    """The newest campaign, or the one chosen when there are several."""
    names = {c["id"]: f"{c['id'].split('-')[0]} · {c['topic']}" for c in campaigns}
    if len(names) == 1:
        return campaigns[0]["id"]
    return st.selectbox("Set", names, format_func=names.get, key=key, label_visibility="collapsed")


def show_posts(tracker: Tracker):
    rows = tracker.rows()
    held = {row["Content ID"].rsplit("-", 1)[0] for row in rows}
    campaigns = [c for c in tracker.campaigns() if c["id"] in held]
    if not campaigns:
        return
    st.space("small")
    left, right = st.columns([2, 3], vertical_alignment="center")
    left.header("Ready posts", anchor=False)
    with right:
        chosen = pick(tracker, campaigns, "home-set")
    found = {row["Channel"]: row for row in rows if row["Content ID"].rsplit("-", 1)[0] == chosen}
    for column, channel in zip(st.columns(4), [c for c in CHANNELS if c in found]):
        content_id = found[channel]["Content ID"]
        with column.container(key=f"card-post-{channel}"):
            with st.container():
                st.markdown(f"{NAMES[channel]}  \n{badge(state(tracker.asset(content_id)))}")
                st.markdown(f"**{safe(found[channel]['Asset title'])}**")
                asset = tracker.asset(content_id)
                extras = [local(asset["scheduled_at"])] if asset["scheduled_at"] else []
                if channel == "linkedin" and (slides := carousel(CAMPAIGNS / chosen)):
                    extras.append(f"{len(slides)}-slide carousel")
                if extras:
                    st.caption("  \n".join(extras))
            st.button("Open", key=f"open-{channel}", on_click=open_post, args=(content_id,), width="stretch")


# One post

def carousel(folder: Path) -> list[Path]:
    """The slides drawn by scripts/cards.py, in order."""
    return sorted((folder / "ready" / "linkedin").glob("slide-*.png"))


def email_page(body: str) -> str:
    """The finished newsletter, for sending by hand."""
    return newsletter_email(body, channels.settings().get("BREVO_SENDER_NAME") or "Agentic Universe (sample)", "")[1]


def show_post(tracker: Tracker, content_id: str):
    try:
        now, asset = tracker.current(content_id), tracker.asset(content_id)
    except TrackerError:
        open_post(None)
        st.rerun()
    campaign_id, channel = content_id.rsplit("-", 1)
    folder = CAMPAIGNS / campaign_id
    facts = data(folder / "fact_bank.json").get("facts", [])
    locked = asset["publish_status"] in ("Publishing", "Published", "Verify manually")

    st.button("Back", icon=":material/arrow_back:", type="tertiary", on_click=open_post, args=(None,))
    main, side = st.columns([5, 3], gap="medium")
    with main.container(key="card-text"):
        st.markdown(f"{NAMES[channel]} {badge(state(asset))}")
        slides = carousel(folder) if channel == "linkedin" else []
        extra = "Carousel" if slides else "Email" if channel == "newsletter" else None
        read, *visuals, edit = st.tabs(["Read", *filter(None, [extra]), "Edit"])
        for tab in visuals:
            with tab:
                if extra == "Email":
                    st.markdown(f"**Subject:** {safe(now['title'])}")
                    st.html(email_page(now["body"]))  # sanitised by Streamlit
                    continue
                pdf = slides[0].with_name("carousel.pdf")
                if pdf.exists():
                    st.download_button("Download the PDF for LinkedIn", pdf.read_bytes(), f"{content_id}-carousel.pdf",
                                       "application/pdf", key=f"carousel-{content_id}")
                for pair in range(0, len(slides), 2):
                    for column, slide in zip(st.columns(2), slides[pair:pair + 2]):
                        column.image(str(slide), width="stretch")
        with edit:
            key = f"{content_id}-{now['version']}"
            title = st.text_input("Title" if channel != "newsletter" else "Subject", now["title"],
                                  key=f"title-{key}", disabled=locked)
            body = st.text_area("Text", now["body"], height=560, key=f"body-{key}", disabled=locked)
            changed = (title.strip(), body.strip()) != (now["title"].strip(), now["body"].strip())
            if st.button("Save edit", disabled=locked or not changed):
                def save():
                    need_name()
                    if not title.strip() or not body.strip():
                        raise TrackerError("The title and text can't be empty")
                    tracker.save_version(content_id, title.strip(), body.strip(), person())
                    write_final(folder, channel, title.strip(), body.strip())
                attempt(save, "Saved. Edited text needs approval again.")
            if asset["approval_status"] == "Approved" and not locked:
                st.caption("Saving a change cancels the approval.")
        with read:
            preview = re.match(r"\s*<!-- preview: (.*?) -->", now["body"])
            st.header(safe(now["title"]), anchor=False)
            if preview:
                st.caption(f"Preview line: {safe(preview[1])}")
            st.markdown(safe(now["body"][preview.end():] if preview else now["body"]))

    result = check_text(channel, now["title"], now["body"], facts)
    with side:
        if asset["approval_status"] == "Approved":
            with st.container(key="card-deliver"):
                deliver(tracker, content_id, channel, now, asset)
        if not locked:
            with st.container(key="card-decide"):
                decision(tracker, content_id, channel, campaign_id, now, asset, result, changed)
        with st.container(key="card-proof", gap=None):
            with st.popover("Sources", icon=":material/link:", type="tertiary"):
                show_evidence(folder, channel, now["body"], facts)
            with st.popover("Agent review", icon=":material/fact_check:", type="tertiary"):
                show_verdict(folder, channel, now["author"])
            with st.popover("Versions", icon=":material/history:", type="tertiary"):
                show_versions(tracker, content_id)


def decision(tracker, content_id, channel, campaign_id, now, asset, result, changed):
    if asset["review_note"]:
        st.warning(safe(asset["review_note"]))
    if changed:
        st.warning("Save your edits before deciding.")
    if asset["approval_status"] == "Pending review":
        st.subheader("Approve", anchor=False)
        how, reason = channels.route(channel, channels.settings())
        (st.warning if how == "live" else st.caption)(reason)
        moment = None
        if st.toggle("Set a time"):
            left, right = st.columns(2)
            soon = datetime.now().replace(minute=0) + timedelta(hours=1)
            day = left.date_input("Date", soon.date(), min_value=datetime.now().date())
            moment = datetime.combine(day, right.time_input("Time", soon.time())).astimezone()
        if result["errors"]:
            st.error("The automatic checks found problems:\n" + "\n".join(f"- {safe(e)}" for e in result["errors"]))
        accepted = not result["errors"] or st.checkbox("I've seen the problems and accept them")
        if st.button("Approve and send" if how == "live" else "Approve", type="primary",
                     disabled=changed or not accepted, width="stretch"):
            def approve():
                need_name()
                if moment and moment <= datetime.now().astimezone():
                    raise TrackerError("Choose a time in the future")
                tracker.approve(content_id, person(), moment or datetime.now().astimezone(), now["content_hash"])
                note = "with known problems" if result["errors"] else None
                tracker.log(campaign_id, f"approve {channel}", "ok", " ".join(
                    filter(None, [f"version {now['version']} by {person()}", note])))
            attempt(approve, f"{NAMES[channel]} approved")
    elif asset["approval_status"] == "Rejected":
        st.write("Rejected. Edit it or ask for a rewrite to bring it back.")

    withdrawing = asset["approval_status"] == "Approved"
    with st.expander("Withdraw or change" if withdrawing else "Ask for changes"):
        reason = st.text_area("What should change?", key=f"reason-{content_id}-{now['version']}", height=90)
        ready = claude_state() == "ready"
        if st.button("Rewrite with Claude", disabled=changed or not ready or busy(), width="stretch",
                     help=None if ready else "Sign in to Claude Code first (see Home)"):
            attempt(lambda: jobs.start("revise", campaign_id, channel, reason), "Rewrite started")
        if asset["approval_status"] != "Rejected" and st.button(
                "Withdraw approval" if withdrawing else "Reject", width="stretch"):
            def reject():
                need_name()
                tracker.reject(content_id, person(), reason)
                tracker.log(campaign_id, f"reject {channel}", "ok", f"{person()}: {reason}")
            attempt(reject, f"{NAMES[channel]} rejected")


def deliver(tracker, content_id, channel, now, asset):
    """What happens to an approved post, and anything the person still has to do."""
    st.subheader(state(asset), anchor=False)
    st.caption(f"Approved by {safe(asset['approved_by'])} for {local(asset['scheduled_at'])}")
    if asset["publish_status"] == "Scheduled" and not publish.running():
        st.error("The publisher is not running. Start the dashboard with: python run.py")
    if asset["last_error"]:
        calm = asset["publish_status"] in ("Dry run", "Published")
        (st.info if calm else st.error)(safe(asset["last_error"]))
    if asset["publish_status"] == "Published":
        st.markdown(f"[Open the published post]({asset['published_url']})"
                    if asset["published_url"] else "Sent. This newsletter has no public link.")
        comment = linkedin_parts(now["body"])[1] if channel == "linkedin" else ""
        if comment and asset["last_error"]:
            st.code(comment, language=None, wrap_lines=True)
            if st.button("I've added the comment", key=f"comment-{content_id}"):
                attempt(lambda: tracker.clear_note(content_id), "Done")
        return
    if asset["publish_status"] == "Manual action needed":
        st.write("Open the email, copy it all into your email app and send it. Then mark it as sent."
                 if channel == "newsletter" else "Post this yourself, then paste its link below." + (
            " Open the formatted page, copy it all and paste it into the editor."
            if channel != "linkedin" else ""))
    if channel == "newsletter":
        st.download_button("Download the email", email_page(now["body"]), f"{content_id}.html", "text/html",
                           key=f"email-{content_id}")
    if channel in ("medium", "substack"):
        st.download_button("Download the formatted page",
                           article_page(now["title"], now["body"], tables=False),
                           f"{content_id}.html", "text/html", key=f"page-{content_id}")
        if "\n|" in now["body"]:
            st.caption(f"{NAMES[channel]} has no tables, so the table becomes a list with the same words.")
    with st.expander("Copy the text"):
        if channel != "linkedin":
            st.text("Title")
            st.code(now["title"], language=None, wrap_lines=True)
        post, comment = linkedin_parts(now["body"]) if channel == "linkedin" else (now["body"], "")
        st.text("Post" if channel == "linkedin" else "Text")
        st.code(post.strip(), language=None, wrap_lines=True)
        if comment.strip():
            st.text("First comment")
            st.code(comment, language=None, wrap_lines=True)
    if asset["publish_status"] in ("Manual action needed", "Verify manually"):
        if asset["publish_status"] == "Verify manually":
            st.warning("This may already be live. Check the platform before doing anything else.")
        sent = channel == "newsletter"
        url = st.text_input("Public link (optional)" if sent else "Published link", key=f"url-{content_id}", placeholder="https://…")
        left, right = st.columns(2)
        if left.button("Mark as sent" if sent else "Mark as published", key=f"done-{content_id}"):
            attempt(lambda: tracker.confirm_published(content_id, url.strip(), person() or "a person"),
                    "Marked as sent" if sent else "Marked as published")
        if asset["publish_status"] == "Verify manually" and right.button(
                "I checked: it isn't there", key=f"absent-{content_id}"):
            attempt(lambda: tracker.confirm_not_published(content_id, person() or "A person"),
                    "Marked as not posted")
    if asset["publish_status"] in ("Failed", "Dry run") and st.button(
            "Queue again", key=f"again-{content_id}"):
        attempt(lambda: tracker.approve(content_id, person(), datetime.now().astimezone(),
                                        now["content_hash"]), "Queued again")


def show_versions(tracker, content_id):
    versions = tracker.versions(content_id)
    for new, old in zip(versions, [*versions[1:], None]):
        st.markdown(f"**Version {new['version']}** · {safe(new['author'])} · {local(new['created_at'])}")
        if old:
            diff = difflib.unified_diff([old["title"], *old["body"].splitlines()],
                                        [new["title"], *new["body"].splitlines()], lineterm="", n=0)
            st.code("\n".join(list(diff)[2:]) or "No change", language="diff", wrap_lines=True)


def show_evidence(folder, channel, body, facts):
    urls = {url for _, url in LINK.findall(body)}
    used = data(folder / "drafts" / "checks.json").get(channel, {}).get("facts", [])
    cited = [f for f in facts if f["url"] in urls]
    st.caption("What the draft relies on, with the exact words from each source.")
    for fact in sorted(cited, key=lambda f: f["id"] not in used):
        if fact["id"] not in used:
            continue
        with st.container(border=True):
            st.markdown(f"**{fact['id']}** · {fact['kind']}  \n{safe(fact['claim'])}")
            st.markdown(f"> {safe(fact['excerpt'])}")
            st.caption(f"{safe(fact['scope'])}  \n[{safe(fact['publisher'])}]({fact['url']})")
    if not used:
        st.write("No sources recorded.")
    others = [f for f in cited if f["id"] not in used]
    if others:
        with st.expander(f"{len(others)} more facts from the same sources"):
            for fact in others:
                st.markdown(f"**{fact['id']}** {safe(fact['claim'])}")


def show_verdict(folder, channel, author):
    result = data(folder / "review" / f"{channel}.json")
    if not result:
        st.info("The review agent has not checked this draft.")
        return
    if author != "agent":
        st.caption("This covers the agent's draft, not the edits a person made later.")
    st.markdown(f"{badge(result['verdict'])} {safe(result.get('summary', ''))}")
    for name, score in result.get("scores", {}).items():
        st.progress(min(max(score, 0), 5) / 5, f"{name.replace('_', ' ').capitalize()}: {score}/5")
    for issue in result.get("issues", []):
        with st.container(border=True):
            st.markdown(f"**{issue['severity'].capitalize()}**: “{safe(issue['quote'])}”")
            st.write(safe(issue["problem"]))
            st.caption(f"Suggested fix: {safe(issue['fix'])}")


# Process

def process(tracker: Tracker):
    st.title("How it was *made*", anchor=False)
    view = st.segmented_control("View", VIEWS, default="Steps", key="view", label_visibility="collapsed") or "Steps"
    {"Steps": show_steps, "Tracker": show_tracker, "Results": show_performance, "Brand rules": brain,
     "Log": execution_log}[view](tracker)


def how_it_works(_):
    """The two design files in docs/, so the dashboard and the repository never disagree."""
    st.title("How it *works*", anchor=False)
    whole, steps = st.tabs(["Architecture", "Every step"])
    with whole:
        st.write("Research and brand memory meet in one shared brain. An orchestrator then runs the agents that "
                 "write and review, and you decide what goes out.")
        with st.container(key="card-architecture"):
            st.image(str(ROOT / "docs" / "architecture.svg"), width="stretch")
        st.caption("Dark boxes are you, lavender boxes are Claude agents, and light boxes are inputs or Python scripts. "
                   "Dashed lines show work or lessons going back.")
    with steps:
        page = (ROOT / "docs" / "workflow.html").read_text(encoding="utf-8")
        st.iframe(page.replace("<body>", '<body class="embed">', 1), height=860)  # our own file, not user content


def show_steps(tracker: Tracker):
    """Each step in one line, with the detail inside."""
    campaigns = tracker.campaigns()
    if not campaigns:
        st.write("Nothing has been created yet.")
        return
    chosen = pick(tracker, campaigns, "process-set")
    campaign = next(c for c in campaigns if c["id"] == chosen)
    folder = CAMPAIGNS / chosen
    done = [finished for _, finished in jobs.progress(chosen)]
    sources = data(folder / "sources" / "index.json") or []
    read = [s for s in sources if s["status"] == "ok"]
    facts = data(folder / "fact_bank.json").get("facts", [])
    strategy, checks = data(folder / "strategy.json"), data(folder / "drafts" / "checks.json")
    reviews = {c: data(folder / "review" / f"{c}.json") for c in CHANNELS}
    assets = {r["Channel"]: tracker.asset(r["Content ID"]) for r in tracker.rows()
              if r["Content ID"].rsplit("-", 1)[0] == chosen}
    approved = {c: a for c, a in assets.items() if a["approval_status"] == "Approved"}
    tried = {c: a for c, a in approved.items() if a["publish_status"] not in ("Not scheduled", "Scheduled")}

    def step(title: str, finished: bool, summary: str):
        icon = ":material/check_circle:" if finished else ":material/radio_button_unchecked:"
        return st.expander(f"**{title}** · {summary if finished else 'not yet'}", icon=icon)

    with st.container(key="steps", gap="small"):
        with step("Input", True, safe(campaign["topic"])[:90]):
            st.write(f"Audience: {data(folder / 'input.json').get('audience', DEFAULT_AUDIENCE)}")
        with step("Research", bool(sources), f"{len(read)} of {len(sources)} sources could be read"):
            for source in sources:
                note = "" if source["status"] == "ok" else " (couldn't be read, so not used)"
                st.markdown(f"- [{safe(source['title'])}]({source['url']}), {safe(source['publisher'])}{note}")
        with step("Facts", bool(facts), f"{len(facts)} claims matched to the exact words in a source"):
            for fact in facts:
                st.markdown(f"- {safe(fact['claim'])} [{safe(fact['publisher'])}]({fact['url']})")
        with step("Strategy", bool(strategy), "one argument, four angles"):
            st.write(safe(strategy.get("thesis", "")))
        with step("Drafts", bool(checks), f"{sum(not c['errors'] for c in checks.values())} of {len(checks)} "
                  "passed the automatic checks"):
            for channel, check in checks.items():
                st.markdown(f"- **{NAMES[channel]}**: {check['words']} words, {len(check['facts'])} facts used")
        with step("Agent review", any(reviews.values()), f"{sum(r.get('verdict') == 'pass' for r in reviews.values())}"
                  f" of {len(CHANNELS)} passed"):
            for channel, review in reviews.items():
                if review:
                    st.markdown(f"**{NAMES[channel]}** {badge(review['verdict'])}  \n{safe(review['summary'])}")
        with step("Your approval", bool(approved), f"{len(approved)} of {len(assets)} approved"):
            for channel, asset in assets.items():
                who = f" by {safe(asset['approved_by'])}, {local(asset['approved_at'])}" if channel in approved else ""
                st.markdown(f"- **{NAMES[channel]}**: {asset['approval_status'].lower()}{who}")
        with step("Publishing", bool(tried), ", ".join(f"{NAMES[c]}: {state(a).lower()}" for c, a in tried.items())):
            for channel, asset in tried.items():
                st.markdown(f"- **{NAMES[channel]}**: {asset['published_url'] or state(asset).lower()}")
    if not done[-1] and st.button("Continue this run", disabled=busy() or claude_state() != "ready"):
        attempt(lambda: jobs.start("create", chosen), "Continuing")


def show_tracker(tracker: Tracker):
    rows = tracker.rows()
    if not rows:
        st.info("No content yet.")
        return
    frame = pd.DataFrame([row | {name: local(row[name]) for name in ("Created date", "Scheduled date/time")}
                          for row in rows])
    frame["Channel"] = frame["Channel"].map(NAMES)
    frame["Source links"] = frame["Source links"].map(json.loads)
    first = ["Content ID", "Asset title", "Channel", "Approval status", "Publish status"]
    order = [*first, *(name for name in frame.columns if name not in first)]
    st.dataframe(frame, hide_index=True, width="stretch", column_order=order, column_config={
        "Content ID": st.column_config.TextColumn(width=165, pinned=True),
        "Topic / campaign": st.column_config.TextColumn(width=130),
        "Channel": st.column_config.TextColumn(width=85),
        "Asset title": st.column_config.TextColumn(width=190),
        "Draft / asset link": st.column_config.TextColumn(width=110),
        "Source links": st.column_config.ListColumn(width=110),
        "Published URL": st.column_config.LinkColumn()})
    export = frame.assign(**{"Source links": frame["Source links"].map("\n".join)})
    st.download_button("Download as CSV", export.to_csv(index=False).encode("utf-8-sig"),
                       "content-tracker.csv", "text/csv")
    st.subheader("Publishing attempts", anchor=False)
    tried = [{"Content ID": row["Content ID"], "Started": local(a["started_at"]),
              "Finished": local(a["finished_at"]), "Outcome": a["outcome"], "URL": a["url"],
              "Error": a["error"]} for row in rows for a in tracker.attempts(row["Content ID"])]
    if tried:
        st.dataframe(pd.DataFrame(tried), hide_index=True, width="stretch")
    else:
        st.write("No publishing attempts yet.")
    with st.expander("Connections"):
        connections()


def connections():
    config = channels.settings()
    if channels.live(config):
        st.warning("Live mode is on. Approved LinkedIn posts and newsletters are really sent.")
    else:
        st.info("Automatic sending is off. Posts wait here for you to post or send them.")
    if not publish.running():
        st.error("The publisher is not running, so scheduled content will wait. Start the dashboard "
                 "with: python run.py")
    for channel in CHANNELS:
        st.markdown(f"**{NAMES[channel]}**: {channels.route(channel, config)[1]}")
    st.caption("Keys and the live switch are in the .env file. Copy .env.example to start.")
    if st.button("Test connections"):
        for name, good, message in channels.check(config):
            (st.success if good else st.info if good is None else st.error)(f"{name}: {safe(message)}")


def show_performance(tracker: Tracker):
    posts = performance.measured(tracker)
    if not posts:
        st.info("Nothing is published yet. Published posts will appear here.")
        return
    ready = claude_ready()
    days = performance.review_days(channels.settings())
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.caption((f"A review runs by itself every {days} days when there are new results and the dashboard "
                  "is open." if days else "Automatic reviews are off.")
                 + f" A lesson needs at least {performance.MIN_POSTS} posts.")
    if right.button("Review now", type="primary", disabled=not ready or bool(jobs.active())
                    or not any(p["history"] for p in posts)):
        attempt(lambda: performance.start_review(tracker), "Review started")

    lessons = tracker.lessons("proposed")
    if lessons:
        st.subheader("Lessons waiting for you")
    known = {p["content_id"]: p for p in posts}
    for lesson in lessons:
        with st.container(border=True):
            st.markdown(f"**{NAMES.get(lesson['channel'], 'All channels')}**")
            text = st.text_area("Lesson", lesson["lesson"], key=f"lesson-{lesson['id']}", height=80,
                                help="You can reword it before approving.")
            st.write(safe(lesson["reason"]))
            st.caption("Based on: " + "; ".join(
                f"{safe(known[i]['title'])} ({known[i]['rate_percent']}% {known[i]['rate_name']})"
                for i in lesson["evidence"] if i in known))
            buttons = st.container(horizontal=True)
            for label, approve in (("Add to the brain", True), ("Reject", False)):
                if buttons.button(label, key=f"{label}-{lesson['id']}"):
                    attempt(lambda: performance.decide(tracker, lesson["id"], approve, person(), text),
                            "Added to the shared brain" if approve else "Lesson rejected")

    reviews = tracker.reviews()
    if reviews:
        report = reviews[0]["report"]
        st.subheader("Latest review")
        with st.container(border=True):
            st.caption(local(reviews[0]["created_at"]))
            st.write(safe(report["summary"]))
            for item in report["posts"]:
                post = known.get(item["content_id"], {"title": item["content_id"], "channel": ""})
                with st.expander(f"{NAMES.get(post['channel'], '')} · {post['title']} · {item['rating']}"):
                    st.markdown(f"{badge(item['rating'])} {safe(item['why'])}")
                    st.markdown(f"**Next time:** {safe(item['improve'])}")
            if report.get("watch"):
                st.markdown("**Worth watching, not proven yet**\n" + "\n".join(
                    f"- {safe(str(w))}" for w in report["watch"]))

    st.subheader("Results")
    for post in posts:
        channel, content_id = post["channel"], post["content_id"]
        value = f"{post['rate_percent']}% {post['rate_name']}" if post.get("rate_percent") is not None \
            else "no rate yet" if post["history"] else "no results yet"
        with st.expander(f"{NAMES[channel]} · {post['title']} · {value}"):
            if post["history"]:
                st.dataframe(pd.DataFrame([{"When": local(h["captured_at"]), **h["numbers"],
                                            "Source": h["source"]} for h in post["history"]]),
                             hide_index=True, width="stretch")
            with st.form(f"result-{content_id}", clear_on_submit=True):
                st.caption("Enter the totals the platform shows now.")
                boxes = st.columns(4)
                numbers = {name: box.number_input(name.capitalize(), min_value=0, step=1)
                           for name, box in zip(performance.FIELDS[channel], boxes)}
                comments = st.text_area("Comments worth learning from (leave out names)", height=80)
                if st.form_submit_button("Save results"):
                    attempt(lambda: performance.add_result(tracker, content_id, numbers, comments),
                            "Results saved")


def brain(_):
    st.write("Every agent reads these files, which keeps the four channels consistent.")
    root = performance.BRAIN
    files = sorted(root.rglob("*.md"), key=lambda p: (p.parent != root, p.name.lower()))
    chosen = st.selectbox("File", files, format_func=lambda p: p.relative_to(root).as_posix())
    if chosen:
        with st.container(key="card-rules"):
            st.markdown(safe(chosen.read_text(encoding="utf-8")))


def execution_log(tracker: Tracker):
    st.subheader("Claude runs", anchor=False)
    if not jobs.all_jobs():
        st.write("No runs started from the dashboard yet.")
    for job in jobs.all_jobs()[:20]:
        with st.expander(f"{local(job['started_at'])} · {job['kind']} {job['channel']} · "
                         f"{job['campaign_id']} · {job['status']}"):
            st.markdown(badge(job["status"]))
            st.write(safe(job["message"]))
            for step in job["steps"]:
                st.caption(f"{local(step['at'])} · {safe(step['text'])}")
    st.subheader("Every step", anchor=False)
    logs = [{"When": local(r["created_at"]), "Campaign": r["campaign_id"], "Step": r["step"],
             "Result": r["status"], "Detail": r["detail"]} for r in tracker.logs()]
    if logs:
        st.dataframe(pd.DataFrame(logs), hide_index=True, width="stretch")
    else:
        st.write("Nothing has run yet.")


def main():
    st.set_page_config("Content engine", ":material/edit_note:", layout="wide")
    st.html(f"<style>{(ROOT / 'app' / 'style.css').read_text(encoding='utf-8')}</style>")
    tracker = Tracker(DB_PATH)
    with st.sidebar:
        st.header(f"Welcome, *{safe(person().split()[0])}*" if person() else "Content *engine*", anchor=False)
        page = st.radio("Page", PAGES, key="page", format_func=PAGES.get, label_visibility="collapsed",
                        on_change=open_post, args=(None,))
        st.space("medium")
        st.text_input("Your name", key="person", placeholder="Needed to approve")
    if message := st.session_state.pop("flash", None):
        st.toast(message)
    last_problem()
    job_panel()
    {"Home": home, "Process": process, "How it works": how_it_works}[page](tracker)


main()
