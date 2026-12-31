"""Build the fact bank: keep only claims whose exact excerpt is in the saved source.

Exit code 2 means too few facts survived, so more research is needed.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import re
import unicodedata

from common import DB_PATH, campaign_dir, read_json, use_utf8, write_json
from tracker import Tracker

KINDS = {"finding", "rule", "forecast", "opinion", "company claim"}
MIN_FACTS, MIN_PUBLISHERS, MIN_EXCERPT_WORDS = 10, 5, 6
UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
WORDS = {word: n for n, word in enumerate(UNITS)} | {w: 20 + 10 * n for n, w in enumerate(TENS)}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "").replace("\u200b", "")
    text = re.sub(r"[\u2018\u2019\u201b]", "'", text)
    text = re.sub(r"[\u201c\u201d\u201f]", '"', text)
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def numbers(text: str) -> set[str]:
    """Numbers in digits or words, so '40%' matches 'forty percent'."""
    text = normalise(text)
    found = {str(float(n.replace(",", ""))) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
    for tens, unit in re.findall(rf"\b(?:({'|'.join(TENS)})(?:[- ])?)?({'|'.join(UNITS)})?\b", text):
        if tens or unit:
            found.add(str(float(WORDS.get(tens, 0) + WORDS.get(unit, 0))))
    return found


def digits(text: str) -> set[str]:
    return {str(float(n.replace(",", ""))) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", normalise(text))}


def problem(claim: dict, sources: dict, texts: dict) -> str | None:
    missing = [k for k in ("id", "claim", "source_id", "excerpt", "scope", "kind")
               if not str(claim.get(k, "")).strip()]
    if missing:
        return "missing " + ", ".join(missing)
    if claim["kind"] not in KINDS:
        return f"unknown kind: {claim['kind']}"
    source = sources.get(claim["source_id"])
    if not source or source["status"] != "ok":
        return "source was not saved"
    excerpt = normalise(claim["excerpt"])
    if len(excerpt.split()) < MIN_EXCERPT_WORDS:
        return "excerpt is too short"
    if excerpt not in texts[claim["source_id"]]:
        return "excerpt is not in the source"
    years = {str(float(y)) for y in re.findall(r"\b(?:19|20)\d\d\b", claim["claim"])}
    known_years = digits(texts[claim["source_id"]] + " " + str(source.get("published", "")))
    extra = digits(claim["claim"]) - numbers(claim["excerpt"]) - (years & known_years)
    if extra:
        return "numbers not in the excerpt: " + ", ".join(sorted(extra))
    return None


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_id")
    folder = campaign_dir(parser.parse_args().campaign_id)
    sources = {item["id"]: item for item in read_json(folder / "sources" / "index.json")}
    texts = {key: normalise((folder / "sources" / f"{key}.txt").read_text(encoding="utf-8"))
             for key, item in sources.items() if item["status"] == "ok"}
    facts, rejected, seen = [], [], set()
    for claim in read_json(folder / "research" / "claims.json")["claims"]:
        reason = problem(claim, sources, texts)
        if not reason and claim["id"] in seen:
            reason = "duplicate ID"
        if reason:
            rejected.append(claim | {"reason": reason})
            continue
        seen.add(claim["id"])
        source = sources[claim["source_id"]]
        facts.append({k: claim[k] for k in ("id", "claim", "kind", "scope", "excerpt", "source_id")}
                     | {"publisher": source["publisher"], "title": source["title"],
                        "published": source.get("published", ""), "source_type": source.get("type", ""),
                        "url": source.get("url") or source["key"]})
    publishers = {fact["publisher"].casefold() for fact in facts}
    enough = len(facts) >= MIN_FACTS and len(publishers) >= MIN_PUBLISHERS
    write_json(folder / "fact_bank.json", {"enough": enough, "facts": facts, "rejected": rejected})
    for claim in rejected:
        print(f"REJECTED {claim.get('id', '?')}: {claim['reason']}")
    summary = f"{len(facts)} facts from {len(publishers)} publishers; {len(rejected)} rejected"
    print(summary + ("" if enough else f" - NOT ENOUGH (need {MIN_FACTS} from {MIN_PUBLISHERS})"))
    Tracker(DB_PATH).log(folder.name, "verify claims", "ok" if enough else "needs research", summary)
    raise SystemExit(0 if enough else 2)


if __name__ == "__main__":
    main()
