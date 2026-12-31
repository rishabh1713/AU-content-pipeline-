"""Read, check and render drafts.

Writers cite facts as links to a fact ID: [McKinsey's survey](F27). Rendering swaps the ID
for the real address, so a writer can never invent or mistype a source link.
"""
from __future__ import annotations

import re
from pathlib import Path

from common import ROOT
from verify_claims import digits, normalise, numbers

LIMITS = {"linkedin": (250, 350), "medium": (1200, 1500), "substack": (900, 1200),
          "newsletter": (350, 500)}
MIN_FACTS = {"linkedin": 2, "medium": 6, "substack": 4, "newsletter": 4}
NOTICE = ("*Sample prepared for a candidate assignment. It does not represent Agentic Universe's "
          "published position.*")
FIRST_COMMENT = "## First comment"
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
CONTRAST = re.compile(r"\b(?:isn't|aren't|wasn't|is not|are not|not)\b[^.!?\n]{1,70}?[,;:.\u2013\u2014-]\s*"
                      r"(?:it's|it is|they're|they are|but)\b", re.I)
AMERICAN = re.compile(r"\b(?:\w+(?:iz(?:e|es|ed|ing|ation)|yz(?:e|ed|ing))|judgment|centers?|"
                      r"programs?|behaviors?|favor\w*|labor)\b", re.I)
KEEP_Z = {"size", "sizes", "sized", "sizing", "prize", "prizes", "seize", "seized", "seizing"}


def parse(text: str) -> tuple[dict, str]:
    """Split a draft into its header fields and body."""
    match = re.match(r"\s*---\r?\n(.*?)\r?\n---\r?\n(.*)", text, re.S)
    if not match:
        return {}, text.strip()
    header = dict(line.split(":", 1) for line in match[1].splitlines() if ":" in line)
    return {k.strip().lower(): v.strip().strip('"') for k, v in header.items()}, match[2].strip()


def banned_phrases() -> list[str]:
    voice = (ROOT / "brain" / "voice.md").read_text(encoding="utf-8")
    section = voice.split("## Banned phrases", 1)[1].split("\n## ", 1)[0]
    return [p.strip().lower() for p in re.split(r"[,/\n]", section) if p.strip()]


def plain(text: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = LINK.sub(r"\1", text)
    text = re.sub(r"^\s*(?:#+|[-*>]|->|\d+\.)\s+", "", text, flags=re.M)
    return re.sub(r"\|[\s:|-]*\||[*_`|]", " ", text)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['\u2019.,-][^\W_]+)*", plain(text))


def syllables(word: str) -> int:
    word = word.lower()
    count = len(re.findall(r"[aeiouy]+", word))
    return max(1, count - (word.endswith("e") and not word.endswith("le") and count > 1))


def readability(text: str) -> tuple[float, float]:
    """Average sentence length and Flesch-Kincaid grade, ignoring headings and tables."""
    lines = [l for l in text.splitlines() if not re.match(r"\s*(?:#|\|)", l)]
    sentences = [s for l in lines for s in re.split(r"(?<=[.!?:])\s+", plain(l)) if len(words(s)) > 2]
    tokens = [w for s in sentences for w in words(s)]
    if not tokens:
        return 0, 0
    length = len(tokens) / len(sentences)
    return length, 0.39 * length + 11.8 * sum(map(syllables, tokens)) / len(tokens) - 15.59


def fact_text(fact: dict) -> str:
    return " ".join(str(fact.get(k, "")) for k in ("claim", "excerpt", "scope", "published",
                                                       "publisher", "title"))


def check(channel: str, header: dict, body: str, facts: list[dict]) -> dict:
    """Return errors that must be fixed, warnings for the reviewer, and a few measurements."""
    errors, warnings = [], []
    by_id = {fact["id"]: [fact] for fact in facts}
    by_url: dict[str, list] = {}
    for fact in facts:
        by_url.setdefault(fact["url"], []).append(fact)
    main, _, comment = body.partition(FIRST_COMMENT)
    text = re.sub(r"(?m)^\s*(?:#\w+\s*)+$", "", main).replace(NOTICE, "")
    title = header.get("subject" if channel == "newsletter" else "title", "")
    if not title:
        errors.append("The title or subject is missing")

    def linked(block):
        found = []
        for _, target in LINK.findall(block):
            match = by_id.get(target) or by_url.get(target)
            if not match:
                errors.append(f"Unknown source: {target}")
            found += match or []
        return found

    in_comment = linked(comment)
    cited = in_comment + linked(main)
    everywhere = digits(" ".join(map(fact_text, cited)))
    for block in [title, header.get("subtitle", ""), header.get("preview", ""),
                  *re.split(r"\n\s*\n", text)]:
        used = [f for _, t in LINK.findall(block) for f in by_id.get(t) or by_url.get(t) or []]
        supported = numbers(" ".join(map(fact_text, used or in_comment)))
        is_heading = block in (title, header.get("subtitle", ""), header.get("preview", ""))
        for number in sorted(digits(plain(block))):
            year = number in everywhere and 1990 <= float(number) <= 2035
            if number not in supported and not year and not (is_heading and number in everywhere):
                errors.append(f"Number {number.removesuffix('.0')} has no matching source in: "
                              f"\"{' '.join(plain(block).split())[:80]}\"")
    if re.search(r"https?://", LINK.sub("", main)):
        errors.append("Bare web address in the text; cite a fact instead")
    distinct = {fact["id"] for fact in cited}
    if len(distinct) < MIN_FACTS[channel]:
        errors.append(f"Uses {len(distinct)} facts; needs at least {MIN_FACTS[channel]}")

    count, (low, high) = len(words(text)), LIMITS[channel]
    if not low <= count <= high:
        errors.append(f"{count} words; should be {low}-{high}")
    lowered = normalise(plain(" ".join([title, *header.values(), text])))
    errors += [f"Banned phrase: {p}" for p in banned_phrases() if re.search(rf"\b{re.escape(p)}", lowered)]
    contrasts = [m[0] for m in CONTRAST.finditer(normalise(plain(text)))]
    if len(contrasts) > 1:
        errors.append(f"'Not X, it's Y' pattern used {len(contrasts)} times: " + " | ".join(contrasts))
    if "agentic universe" in lowered:
        errors.append("The text must not mention Agentic Universe; the notice is added automatically")
    length, grade = readability(text)
    if length > 22:
        errors.append(f"Sentences average {length:.0f} words; keep the average to 22 or fewer")
    if grade > 13:
        warnings.append(f"Reading grade is {grade:.0f}; aim for 13 or lower")
    odd = sorted({m[0].lower() for m in AMERICAN.finditer(plain(text))} - KEEP_Z)
    if odd:
        warnings.append("Check for American spelling: " + ", ".join(odd))

    if channel == "linkedin":
        if re.search(r"(?m)^#{1,6}\s", main):
            errors.append("LinkedIn posts cannot use headings")
        tags = re.findall(r"(?<!\w)#\w+", main)
        if not 3 <= len(tags) <= 5:
            errors.append(f"{len(tags)} hashtags; use 3-5")
    elif channel == "medium":
        if len(re.findall(r"(?m)^##\s", main)) < 4:
            errors.append("Needs at least 4 headings")
        if not re.search(r"(?m)^\|", main):
            errors.append("Needs one table")
    elif channel == "newsletter":
        if len(title) >= 50:
            errors.append(f"Subject is {len(title)} characters; keep it under 50")
        if not header.get("preview"):
            errors.append("The preview line is missing")
        for label in ("What happened", "What it means"):
            if len(re.findall(label, main, re.I)) != 3:
                errors.append(f"Needs exactly three '{label}' sections")
    if channel in ("medium", "substack") and not header.get("subtitle"):
        errors.append("The subtitle is missing")
    return {"errors": list(dict.fromkeys(errors)), "warnings": warnings, "words": count,
            "sentence_length": round(length, 1), "grade": round(grade, 1), "facts": sorted(distinct)}


def shared_phrases(first: str, second: str, size: int = 8) -> list[str]:
    """Runs of wording that appear in both drafts."""
    def runs(text):
        tokens = [w.lower() for w in words(text.replace(NOTICE, "").partition(FIRST_COMMENT)[0])]
        return [tuple(tokens[i:i + size]) for i in range(len(tokens) - size + 1)]
    other, found, previous = set(runs(second)), [], False
    for run in runs(first):
        if run in other and not previous:
            found.append(" ".join(run))
        previous = run in other
    return found


def render(channel: str, header: dict, body: str, facts: list[dict]) -> tuple[str, str]:
    """Return the title and publication-ready text."""
    by_id = {fact["id"]: fact for fact in facts}

    def address(match):
        fact = by_id.get(match[2])
        return f"[{match[1]}]({fact['url']})" if fact else match[0]

    if channel == "linkedin":
        main, _, comment = body.partition(FIRST_COMMENT)
        used = [by_id[t] for _, t in LINK.findall(main) if t in by_id]
        links = [f"- [{f['publisher']}: {f['title']}]({f['url']})" for f in used]
        links += [line for line in LINK.sub(address, comment).strip().splitlines() if LINK.search(line)]
        unique = {LINK.search(line)[2]: line for line in reversed(links)}
        text = LINK.sub(r"\1", main).strip()
        return header["title"], "\n".join([text, "", FIRST_COMMENT, "Sources:", *reversed(unique.values())])
    text = LINK.sub(address, body).strip()
    if channel == "newsletter":
        return header["subject"], f"<!-- preview: {header['preview']} -->\n\n{text}\n\n---\n\n{NOTICE}"
    return header["title"], f"*{header['subtitle']}*\n\n{text}\n\n---\n\n{NOTICE}"


def check_text(channel: str, title: str, text: str, facts: list[dict]) -> dict:
    """Check finished text, including a person's edits."""
    header, body = {"title": title}, text.replace(NOTICE, "").rstrip().removesuffix("---")
    if channel == "newsletter":
        preview = re.match(r"\s*<!-- preview: (.*?) -->", body)
        header = {"subject": title, "preview": preview[1] if preview else ""}
        body = body[preview.end():] if preview else body
    elif channel != "linkedin":
        subtitle = re.match(r"\s*\*([^*\n]+)\*\s*\n", body)
        header["subtitle"] = subtitle[1] if subtitle else ""
        body = body[subtitle.end():] if subtitle else body
    result = check(channel, header, body, facts)
    if channel != "linkedin" and NOTICE not in text:
        result["errors"].append("The sample notice is missing")
    return result


def write_final(folder: Path, channel: str, title: str, text: str) -> Path:
    path = folder / "final" / f"{channel}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {title}\n\n{text}\n", encoding="utf-8")
    return path


def load(path: Path) -> tuple[dict, str]:
    return parse(path.read_text(encoding="utf-8-sig"))
