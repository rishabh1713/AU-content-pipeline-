import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_sources  # noqa: E402
from fetch_sources import SourceError, check_public, check_url  # noqa: E402
from verify_claims import numbers, problem, normalise  # noqa: E402

TEXT = "In 2026, forty percent of respondents from large \u201corganisations\u201d report scaling AI\u2011agents, up from 27 percent."


class UrlTest(unittest.TestCase):
    def test_social_sites_are_blocked(self):
        for url in ("https://www.linkedin.com/x", "https://in.linkedin.com/x", "https://x.com/a",
                    "https://lnkd.in/a", "https://mobile.twitter.com/a", "file:///etc/passwd"):
            with self.assertRaises(SourceError, msg=url):
                check_url(url)

    def test_similar_names_are_allowed(self):
        check_url("https://netflix.com/a")
        check_url("https://example.com/linkedin.com")

    def test_local_addresses_are_refused(self):
        for url in ("http://127.0.0.1/", "http://localhost/", "http://192.168.1.1/", "http://[::1]/"):
            with self.assertRaises(SourceError, msg=url):
                check_public(url)

    def test_redirect_to_blocked_site_is_refused(self):
        reply = mock.MagicMock(is_redirect=True, headers={"Location": "https://www.linkedin.com/p"})
        reply.__enter__.return_value = reply
        with mock.patch.object(fetch_sources, "check_public"), \
                mock.patch("requests.get", return_value=reply) as get:
            with self.assertRaisesRegex(SourceError, "LinkedIn"):
                fetch_sources.get("https://example.com/a")
        self.assertEqual(get.call_count, 1)


class ExtractTest(unittest.TestCase):
    def test_article_is_kept_when_the_extractor_drops_it(self):
        lines = [f"Paragraph {n} explains one more part of the argument." for n in range(40)]
        page = ("<html><body><nav><p>Menu item that should not appear here</p></nav>"
                + "".join(f"<p>{line}</p>" for line in lines) + "</body></html>").encode()
        with mock.patch("trafilatura.extract", return_value="Short teaser only."):
            text = fetch_sources.html_text(page)
        self.assertIn(lines[39], text)
        self.assertNotIn("Menu item", text)


class ClaimTest(unittest.TestCase):
    def check(self, **changes):
        claim = {"id": "F1", "claim": "In 2026, 40% scale agents, up from 27%.", "source_id": "S01",
                 "excerpt": 'forty percent of respondents from large "organisations" report scaling'
                            " AI-agents, up from 27 percent", "scope": "Global", "kind": "finding"}
        return problem(claim | changes, {"S01": {"status": "ok"}}, {"S01": normalise(TEXT)})

    def test_good_claim_with_different_punctuation_passes(self):
        self.assertIsNone(self.check())

    def test_bad_claims_are_rejected(self):
        self.assertIn("not in the source", self.check(excerpt="fifty percent of all banks in India agree"))
        self.assertIn("41", self.check(claim="41% scale agents."))
        self.assertIn("2025", self.check(claim="In 2025, 40% scale agents."))
        self.assertIn("scope", self.check(scope=" "))
        self.assertIn("not saved", self.check(source_id="S09"))
        self.assertIn("too short", self.check(excerpt="forty percent"))
        self.assertIn("kind", self.check(kind="fact"))

    def test_number_words(self):
        self.assertEqual(numbers("Thirty-seven of 1,200"), {"37.0", "1200.0"})


class CommandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.env = os.environ | {"CONTENT_CAMPAIGNS_DIR": str(self.dir / "c"),
                                 "CONTENT_DB": str(self.dir / "t.db")}

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", env=self.env)

    def test_file_input_to_fact_bank(self):
        document = self.dir / "note.txt"
        document.write_text(TEXT, encoding="utf-8")
        made = self.run_script("intake.py", "--file", document)
        self.assertEqual(made.returncode, 0, made.stderr)
        campaign = made.stdout.strip()
        folder = self.dir / "c" / campaign
        again = self.run_script("intake.py", "--file", document)
        self.assertIn(f"DUPLICATE {campaign}", again.stderr)

        (folder / "research" / "evidence.json").write_text(json.dumps(
            {"sources": [{"url": "https://www.linkedin.com/p", "publisher": "X"}]}))
        fetched = self.run_script("fetch_sources.py", campaign)
        self.assertEqual(fetched.returncode, 0, fetched.stderr)
        self.assertIn("1 of 2 sources readable", fetched.stdout)
        self.assertIn("LinkedIn", fetched.stdout)

        report = self.dir / "report.md"
        report.write_text("The downloaded report text.", encoding="utf-8")
        self.assertNotEqual(self.run_script("fetch_sources.py", campaign, "--supply", "S99",
                                            report).returncode, 0)
        for args in (("--supply", "S02", report), (), ("--refresh", "S02")):
            supplied = self.run_script("fetch_sources.py", campaign, *args)
            self.assertIn("2 of 2 sources readable", supplied.stdout, supplied.stderr)

        claim = {"id": "F1", "claim": "40% scale agents.", "source_id": "S01", "kind": "finding",
                 "scope": "Global", "excerpt": "forty percent of respondents from large"}
        (folder / "research" / "claims.json").write_text(json.dumps(
            {"claims": [claim, claim, claim | {"id": "F2", "claim": "99% do."}]}))
        checked = self.run_script("verify_claims.py", campaign)
        self.assertEqual(checked.returncode, 2, checked.stderr)
        bank = json.loads((folder / "fact_bank.json").read_text(encoding="utf-8"))
        self.assertEqual([f["id"] for f in bank["facts"]], ["F1"])
        self.assertEqual(len(bank["rejected"]), 2)

    def test_bad_input_is_refused(self):
        for args in ((), ("--url", "https://x.com/a"), ("--file", self.dir / "none.pdf")):
            self.assertNotEqual(self.run_script("intake.py", *args).returncode, 0)
        self.assertNotEqual(self.run_script("fetch_sources.py", "../..").returncode, 0)


if __name__ == "__main__":
    unittest.main()
