# How it is built

![Input goes to the research agents, then the shared brain, then the orchestrator and its agents. You approve, the posts go out, and approved lessons return to the brain](architecture.svg)

This diagram is also a page of its own, `architecture.html`. Open `workflow.html` in a browser for the diagram and every step in one interactive page ([as a picture](workflow.png)).

**Claude does the judgement; Python does anything that must be exact.** Agents pass their work on as files in `campaigns/<id>/`, so a stopped run continues from the last finished stage.

### Safeguards
- **Nothing unapproved can go out.** Approval is tied to the exact text. Any edit cancels it, and the publisher checks again just before sending.
- **Claude never decides for you.** In the chat it records an approval only when you give one. Runs started from the dashboard can draw the carousel and reserve dates, but can't approve or publish, and can't read your keys.
- **No invented facts.** A claim is rejected if its excerpt or numbers aren't in the saved source.
- **No accidental duplicates.** Clear temporary errors get three tries. If a post *might* have gone out, it is marked "Verify manually" and never retried.
- **Live sending is off** until `.env` says `PUBLISH_LIVE=yes`. Newsletters are refused for lists above 10 contacts unless you raise the limit.

## Tools and integrations

| Need | Used | Cost |
|---|---|---|
| Orchestration, writing, review | Claude Code with subagents (Opus and Sonnet) | Your existing Claude plan |
| Interface | A Streamlit dashboard, and the chat with your agent | Free |
| Carousel | Pillow and the open Source Sans and Source Serif fonts | Free |
| Tracker | SQLite | Free |
| LinkedIn | Official Share on LinkedIn API | Free |
| Newsletter | Finished email in the dashboard, sent by hand. An optional Brevo connection is built but not used | Free |
| Medium, Substack | Formatted page to paste, then the link is recorded | Free |

### Why these choices
- **Claude Code instead of n8n:** most of this work is judgement with feedback loops, and prompts, rules and code can be reviewed together in Git.
- **SQLite instead of a sheet:** the approval check and the publishing claim must happen in one step, which a shared sheet can't guarantee.
- **Medium and Substack by hand:** neither offers new users an open publishing API, and automating their editors would go against the brief's rule on platform terms.

## Assumptions
- LinkedIn speaks as the person posting ("I") and doesn't mention the company. The other three use the company's "we" and carry a sample notice.
- The brand rules in `brain/` come from the brief, the public website and public posts. Agentic Universe has not reviewed them.
- Word limits and the 3-post minimum for a lesson are our own judgement.

## Limitations
- **Live sending is untested.** LinkedIn and Brevo were tested against a stand-in server, not with real accounts.
- **The topic isn't proven as worded.** We found no source showing that enterprises are moving to agentic operating systems, so the articles argue for a direction instead of reporting a trend.
- **Some sources can't be read.** Gartner and McKinsey refuse automated reading, so some of their figures come from articles that quote them. The fact bank says which.
- **LinkedIn and X are never scraped.** Trend research uses the open web only.
- **LinkedIn's first comment,** with the source links, is pasted by hand. The free API can't add comments.
- **The learning loop has only been tried with made-up results,** because nothing has been published yet.
- **Automatic sending needs a running publisher:** `python scripts/publish.py --loop`, or the dashboard. Anything missed goes out the next time it runs.
- **The carousel is posted by hand.** The LinkedIn connection sends text only.
- **One user, one computer.** The tracker is a local file.

## Folders

| Folder | Contents |
|---|---|
| `.claude/agents`, `.claude/commands` | The 13 agents and three commands |
| `brain/` | What every agent knows about the company, voice, audience and channels |
| `campaigns/` | Research, facts, drafts, visuals and ready-to-post files for each campaign |
| `scripts/` | Fetching, checking, drawing, tracking, publishing |
| `app/` | The dashboard: `python run.py` |
| `sample_data/` | The tracker and log that ship with the repository |
| `tests/` | 81 tests: `python tests/run_all.py` |

Saved copies of third-party pages are not committed. Before rewriting a sample campaign on a new computer, fetch them again with `python scripts/fetch_sources.py C003-c0bdc8`.
