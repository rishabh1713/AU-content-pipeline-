# Test report: the assignment topic

**Result: passed.** The engine turned the assignment's topic and audience into four reviewed posts, a LinkedIn carousel and reserved dates. No post was sent, because none is approved.

| | |
|---|---|
| Topic | Why enterprises are moving from standalone AI tools to agentic operating systems |
| Audience | BFSI leaders, CIOs / CTOs, digital transformation leaders and enterprise AI practitioners |
| Campaign | `C004-c0bdc8` |
| Date | 31 December 2026 |
| Run time | About 24 minutes of working time, over three parts |

**This was not one unbroken run.** It stopped twice: once at the Claude usage limit, and once when the session restarted. Each time it continued from its last finished stage, and the first time an instruction that skipped the carousel was fixed before continuing. An earlier campaign on the same topic, `C003-c0bdc8`, went from brief to four reviewed drafts without a break in under 18 minutes, before the carousel step existed.

## What each stage produced

| Stage | Result |
|---|---|
| Research | 12 evidence sources found, 10 of them readable |
| Fact check | 36 facts, each matched to exact words in its source |
| Automatic checks | All four posts: no errors or warnings |
| Agent review | Round 1 sent all four back and corrected the facts and strategy. Round 2 passed all four |
| Carousel | 8 slides. One label was too long, was refused, and was corrected |
| Dates | Reserved for all four posts |

## The posts

| Channel | Title | Words | Reading grade |
|---|---|---|---|
| [LinkedIn](../campaigns/C004-c0bdc8/final/linkedin.md) with [carousel](../campaigns/C004-c0bdc8/ready/linkedin/carousel.pdf) | Faster summary, same wait for the customer | 331 | 7.7 |
| [Medium](../campaigns/C004-c0bdc8/final/medium.md) | Where Is the Off Switch When Three AI Agents Work on One Loan? | 1,473 | 8.0 |
| [Substack](../campaigns/C004-c0bdc8/final/substack.md) | Should you commit to an agentic operating system before the first job is finished? | 1,194 | 8.1 |
| [Newsletter](../campaigns/C004-c0bdc8/final/newsletter.md) | What has your AI agent actually finished? | 487 | 7.7 |

![The eight carousel slides](../campaigns/C004-c0bdc8/visuals/preview.png)

## Against the brief

| Requirement | Result |
|---|---|
| Research with source links | Met: [fact bank](../campaigns/C004-c0bdc8/fact_bank.json) |
| One central thesis | Met: [strategy](../campaigns/C004-c0bdc8/strategy.json) |
| Four distinct assets | Met: a delayed claim, a control design, an argument about commitment, and a news briefing |
| Checks for claims, language, readability and voice | Met |
| Edit, approve and reject before distribution | Met: all four are waiting for a person |
| One-view tracker | Met: [tracker](../sample_data/tracker.csv) |
| Publishing or a clear manual handoff | Manual handoff ready. Live publishing is not proven |

## Known issues

- **Newsletter, worth fixing:** "other listed regulated entities" could be read as stock-exchange listed. It means the entities RBI names.
- **LinkedIn, suggested:** the middle spends three paragraphs on survey figures, which weakens the main point.
- **The topic isn't proven as worded.** The sources don't show that enterprises are moving to agentic operating systems, so the posts argue when a shared layer makes sense.
- **Two sources, BCG and Gartner, refused automated reading** and were left alone. Gartner's figures come from a Reuters report.
