![One idea in, four posts out](docs/hero.svg)

# Content engine

Tell Claude a topic, or give it a link or file. It researches the subject, checks the facts, and prepares a LinkedIn post with a carousel, a Medium article, a Substack essay and a newsletter. You approve each one in the dashboard or the chat.

## Start

1. Install [Claude Code](https://code.claude.com/docs/en/setup) and [Python 3.11 or later](https://www.python.org/downloads/).
2. Open Claude Code in any folder and say:

> Clone https://github.com/rishabh1713/AU-content-pipeline- , set it up and open the dashboard.

Claude downloads the project, installs what it needs (about 2 minutes) and opens the dashboard at http://localhost:8501. Type a topic, paste a link or drop a file, click **Create posts**, and the agents do the rest. Claude may ask you to allow some steps.

**Without an agent:** run this from the project folder. The first run also sets everything up.

```
python run.py
```

**If you are the AI agent:** read [CLAUDE.md](CLAUDE.md) first, then follow its sections 1 to 3. In short: run `python setup.py`, then start the dashboard with `python run.py` as a background task that stays running. Both work from any folder if you give the full path. Finish by giving the person the dashboard's address.

## Then just talk to it

| Say something like | What happens |
|---|---|
| "Write about RBI's new AI guidance" | A full set of four posts, in about 20 minutes |
| "Set this up for my company" | A few questions, then it writes in your brand's voice |
| "What's waiting for me?" | Every post with its date and status |
| "Make the LinkedIn opening sharper" | A new version for you to approve |
| "Approve the LinkedIn post" | It is scheduled for its date |
| "It's live, here's the link" | The tracker records it |

## How it works

![Claude researches and writes, you approve, then each post goes out on its date](docs/flow.svg)

**See the whole system:** open `docs/workflow.html` in a browser. It has the architecture and every step in one interactive page. The same diagrams are in the dashboard under **How it works**, and the architecture also has its own page, `docs/architecture.html`. On GitHub, view the [architecture](docs/architecture.svg) or the [full page as a picture](docs/workflow.png).

## See a finished example

This carousel goes with the sample LinkedIn post.

![The seven slides of the sample LinkedIn carousel](campaigns/C003-c0bdc8/visuals/preview.png)

| Planned for | Channel | Post | Ready to use |
|---|---|---|---|
| Tue 5 Jan 2027, 09:00 | LinkedIn | [The work between the tools](campaigns/C003-c0bdc8/final/linkedin.md) | [Carousel](campaigns/C003-c0bdc8/ready/linkedin/carousel.pdf) · [Text](campaigns/C003-c0bdc8/ready/linkedin/post.txt) |
| Wed 6 Jan 2027, 10:00 | Medium | [What should an agentic operating system actually do?](campaigns/C003-c0bdc8/final/medium.md) | [Formatted page](campaigns/C003-c0bdc8/ready/medium/article.html) |
| Thu 7 Jan 2027, 08:30 | Newsletter | [Which of your AI systems can act?](campaigns/C003-c0bdc8/final/newsletter.md) | [Email](campaigns/C003-c0bdc8/ready/newsletter/email.html) |
| Fri 8 Jan 2027, 10:00 | Substack | [If one layer runs your AI agents, who owns the rules?](campaigns/C003-c0bdc8/final/substack.md) | [Formatted page](campaigns/C003-c0bdc8/ready/substack/article.html) |

Times are in India. Every claim is in the [fact bank](campaigns/C003-c0bdc8/fact_bank.json) with its source and exact quote.

## Good to know

- **Free to run.** It uses your existing Claude plan and no other paid tools. A full run uses a good part of a Pro plan's limit.
- **Nothing is sent by accident.** You post by hand from the ready files, and the finished newsletter is in the dashboard. Automatic sending through [LinkedIn or Brevo](docs/connect-accounts.md) is optional.
- **Carousel and dates come from the chat.** Posts made with the dashboard's button come without them for now; ask Claude in the chat to add them.
- **Real sending is untested.** The connections were tested against a stand-in server, not with live accounts.

## For evaluators

| Looking for | Where |
|---|---|
| Tracker with all required fields | [tracker.csv](sample_data/tracker.csv) |
| Test on the assignment topic | [test-report.md](docs/test-report.md) |
| Log of successful runs | [execution-log.md](sample_data/execution-log.md) |
| Architecture, tool choices, assumptions and limits | [architecture.md](docs/architecture.md) |
| Approval and failure handling | Run `python scripts/demo_controls.py` |
| How the agent is instructed | [CLAUDE.md](CLAUDE.md) |

Built for the Agentic Universe interview assignment. The articles are samples and don't represent the company's published position.
