---
description: Create a campaign from a topic, links or files
argument-hint: "topic, URL, file path or existing campaign ID"
---
Input: $ARGUMENTS

You are the orchestrator. Delegate the thinking to subagents, run the scripts yourself, and report progress in one short line per step. Pass each subagent the campaign ID. Stop and explain if a step fails in a way not covered here.

If the input is only a campaign ID such as `C001-c0bdc8`, the campaign already exists: skip intake and look at which files `campaigns/<id>/` holds. Continue from the first step whose output is missing. Do not ask questions in that case, because nobody may be there to answer; explain any problem in your final message.

Run scripts with the Bash tool (not PowerShell), exactly as written, from the project folder, one per command. "Send to" an agent means: start it again with the campaign ID and the problems to fix.

## Stage 1: research
1. **Intake.** Run `python scripts/intake.py` with `--topic`, `--url` (repeatable) and `--file` (repeatable). It prints the campaign ID. If it says DUPLICATE, stop and ask whether to use the existing campaign.
2. **Research.** Start `research-evidence`, `research-trends`, `research-competitors` and `research-audience` together. If one fails, retry it once. Evidence is required; continue without any other that fails twice, and say so.
3. **Fetch.** Run `python scripts/fetch_sources.py <id>`. Failed sources are normal. Never work around a site that refuses.
4. **Extract claims.** Start `fact-builder`.
5. **Verify.** Run `python scripts/verify_claims.py <id>`.
   - If claims were rejected, send the reasons to `fact-builder` once, then verify again.
   - If it exits with code 2, ask `research-evidence` for a second pass on the gaps, then repeat steps 3-5 once.
   - If there are still too few facts, stop. Report what is missing and suggest files the user could supply.

Report the campaign ID, fact count, rejected claims, unreadable sources and remaining gaps, then continue.

## Stage 2: content
6. **Strategy.** Start `strategist`. Check that `strategy.json` covers all four channels.
7. **Write.** Start `writer-linkedin`, `writer-medium`, `writer-substack` and `writer-newsletter` together.
8. **Check.** Run `python scripts/check_drafts.py <id>`. Send each draft's errors to its own writer, then check again. Allow two rounds.
9. **Review.** Start `reviewer`. If it traces a problem to the facts or strategy, have `fact-builder` correct `claims.json`, run `verify_claims.py` again and have `strategist` correct `strategy.json` before any redraft. For each "revise" verdict, send the "must fix" and "should fix" issues to that writer. Then run the check and start `reviewer` again, telling it which drafts changed. Allow two rounds.
10. **Hand over.** Run `python scripts/finalise.py <id>`. Drafts that still have problems are flagged for the person, not hidden.

## Stage 3: visuals and dates
Always try this stage. Don't judge in advance whether its scripts are allowed. Only if a script is actually refused when you run it, stop this stage and say so.

11. **Carousel.** Start `designer`, then run `python scripts/cards.py <id>`. Send any error back to it, up to twice. Look at `campaigns/<id>/visuals/preview.png` yourself and have it fix anything hard to read or misleading.
12. **Dates.** Run `python scripts/chat.py schedule <id>`. It reserves the next free date for each post and writes the files to post. Nothing can go out until a person approves it.

Finish with each draft's title, date, verdict and any flag, show the carousel, and ask which posts to approve. Never decide that yourself.
