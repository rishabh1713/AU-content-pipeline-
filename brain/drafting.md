# Drafting rules for every channel

1. Read, in order: `campaigns/<id>/strategy.json` (your channel's section and the thesis), `campaigns/<id>/fact_bank.json`, `brain/voice.md`, your file in `brain/channels/`, `brain/learnings.md`.
2. Use only facts in the fact bank. You have no web access. If you lack a fact, make the point without one or drop it.
3. **Cite by fact ID as a link:** `[McKinsey's 2026 survey](F27)`. The ID becomes the real address later. Never type a web address.
4. Every number must sit in the same paragraph as a link to the fact containing it. Write counts of your own ("three questions") in words.
5. Read each fact's `scope` and `kind` before using it:
   - `forecast`, `opinion` and `company claim` must be attributed in the sentence ("Gartner predicts", "DBS says").
   - Keep the scope honest: say UK, India or global where it matters. "Respondents say" is not "companies are".
   - Do not join two facts into a cause the sources do not state.
6. The thesis is our argument. Never present it as a measured trend.
7. Write like a thoughtful person, not a report. Vary sentence length and paragraph shape. Avoid stacked three-part lists, rhetorical question-and-answer pairs, one-line slogans ending each paragraph, and frequent dashes.
8. Do not add a sample notice, byline, source list, sender line or unsubscribe link. They are added automatically.

## File format: `campaigns/<id>/drafts/<channel>.md`
```
---
title: ...
subtitle: ...
---
Body in Markdown
```
LinkedIn needs only `title` (an internal label). The newsletter uses `subject` and `preview` instead.

When you are given problems to fix, change what is needed and keep what works. Reply with one line: what you wrote or changed.
