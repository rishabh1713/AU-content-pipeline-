"""Check a campaign's drafts and how much they repeat each other.

Exit code 1 means at least one draft has errors.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
from itertools import combinations

from common import DB_PATH, campaign_dir, read_json, use_utf8, write_json
from drafts import check, load, shared_phrases
from tracker import CHANNELS, Tracker


def check_campaign(folder) -> dict:
    facts = read_json(folder / "fact_bank.json")["facts"]
    drafts = {c: load(folder / "drafts" / f"{c}.md") for c in CHANNELS
              if (folder / "drafts" / f"{c}.md").exists()}
    results = {c: check(c, header, body, facts) for c, (header, body) in drafts.items()}
    for first, second in combinations(drafts, 2):
        shared = shared_phrases(drafts[first][1], drafts[second][1])
        if len(shared) > 2:
            results[second]["errors"].append(f"Repeats {first}: " + " | ".join(shared[:4]))
        elif shared:
            results[second]["warnings"].append(f"Shares wording with {first}: " + " | ".join(shared))
    return results


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_id")
    folder = campaign_dir(parser.parse_args().campaign_id)
    results = check_campaign(folder)
    if not results:
        raise SystemExit("No drafts found")
    write_json(folder / "drafts" / "checks.json", results)
    for channel, result in results.items():
        print(f"\n{channel.upper()}: {'PASS' if not result['errors'] else 'FIX'} - {result['words']} words,"
              f" {result['sentence_length']} words/sentence, grade {result['grade']},"
              f" {len(result['facts'])} facts")
        for kind in ("errors", "warnings"):
            for message in result[kind]:
                print(f"  {kind[:-1]}: {message}")
    failed = [c for c, r in results.items() if r["errors"]]
    Tracker(DB_PATH).log(folder.name, "check drafts", "needs revision" if failed else "ok",
                         f"needs work: {', '.join(failed)}" if failed else f"{len(results)} drafts passed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
