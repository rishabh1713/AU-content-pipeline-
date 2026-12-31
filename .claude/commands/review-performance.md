---
description: Review published results and propose lessons for a person to approve
argument-hint: "review ID"
---
Review: $ARGUMENTS

The dashboard prepares the review and starts this. If no review ID is given, tell the person to use Process → Results → Review now, and stop. Do not ask questions: nobody may be there to answer.

1. Start `performance-analyst` with the review ID.
2. Run `python scripts/performance.py save <review ID>` exactly as written, with the Bash tool (not PowerShell), from the project folder.
3. If it says NOT SAVED, start `performance-analyst` again with the problems, then save again. Allow two rounds.

Finish with the summary and the number of lessons waiting. Never edit `brain/` or approve a lesson: only a person does that.
