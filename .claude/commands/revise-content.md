---
description: Rewrite one draft using a person's feedback
argument-hint: "campaign ID, channel, and optionally feedback"
---
Request: $ARGUMENTS

If no feedback is given above, read it from `campaigns/<id>/feedback/<channel>.md`. Run scripts exactly as written, from the project folder, one per command. Do not ask questions: nobody may be there to answer.

1. Start that channel's writer and pass on the feedback. Ask it to read the latest text in `campaigns/<id>/final/<channel>.md`, which may include a person's edits, and write a revised `campaigns/<id>/drafts/<channel>.md` that keeps those edits, uses fact IDs for links and applies the feedback.
2. Run `python scripts/check_drafts.py <id>` with the Bash tool (not PowerShell) and send any errors for this channel back to the writer, up to twice.
3. Start `reviewer` for this channel only, comparing it with the other three drafts. Send back "must fix" issues once.
4. Run `python scripts/finalise.py <id> --channel <channel>`.

The revised draft returns to "Pending review". Never approve, schedule or publish it.
