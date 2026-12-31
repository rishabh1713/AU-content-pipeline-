"""Save the text of every evidence source, and record the ones that could not be read.

Reads research/supplied.json and research/evidence.json. Running it again only fetches
sources that are new or previously failed. If a site refuses, a person can download the
document and attach it: fetch_sources.py <id> --supply S05 report.pdf
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import hashlib
import io
import ipaddress
import shutil
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from common import DB_PATH, FILE_TYPES, campaign_dir, file_text, read_json, use_utf8, write_json
from tracker import Tracker

BLOCKED = ("linkedin.com", "lnkd.in", "x.com", "twitter.com", "t.co")
USER_AGENT = "content-engine-research/1.0"
MAX_BYTES = 15_000_000
MIN_WORDS = 120


class SourceError(Exception):
    pass


def check_url(url: str):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme not in ("http", "https") or not host:
        raise SourceError("not a web address")
    if any(host == site or host.endswith("." + site) for site in BLOCKED):
        raise SourceError("LinkedIn and X are not accessed by this pipeline; paste the text instead")


def check_public(url: str):
    """Refuse addresses on this computer or a private network."""
    parts = urlsplit(url)
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except OSError:
        raise SourceError("site not found") from None
    if any(not ipaddress.ip_address(item[4][0].split("%")[0]).is_global for item in found):
        raise SourceError("private network address")


def get(url: str) -> tuple[bytes, str, str]:
    """Return (body, content type, final URL), checking every redirect."""
    import requests
    for _ in range(6):
        check_url(url)
        check_public(url)
        try:
            with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=(8, 20),
                              allow_redirects=False, stream=True) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers["Location"])
                    continue
                if reply.status_code != 200:
                    raise SourceError(f"HTTP {reply.status_code}")
                body = b""
                for chunk in reply.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SourceError("file is too large")
                return body, reply.headers.get("Content-Type", "").lower(), url
        except requests.RequestException as error:
            raise SourceError(type(error).__name__) from None
    raise SourceError("too many redirects")


def allowed_by_robots(url: str) -> bool:
    parts = urlsplit(url)
    try:
        body, _, _ = get(f"{parts.scheme}://{parts.netloc}/robots.txt")
    except SourceError:
        return True
    rules = RobotFileParser()
    rules.parse(body.decode("utf-8", "replace").splitlines())
    return rules.can_fetch(USER_AGENT, url)


def html_text(body: bytes) -> str:
    """Extract the article. Some layouts make the extractor drop most of it, so compare
    with a plain list of the page's paragraphs and keep that if it is much longer."""
    import trafilatura
    from lxml import etree, html
    article = trafilatura.extract(body, include_tables=True, favor_recall=True) or ""
    try:
        page = html.fromstring(body)
    except (ValueError, etree.ParserError):
        return article
    for element in page.xpath("//script|//style|//nav|//footer|//header|//form|//noscript"):
        element.drop_tree()
    lines = [" ".join(e.text_content().split())
             for e in page.xpath("//p|//h2|//h3|//h4|//li[not(.//p)]|//td[not(.//p)]")]
    paragraphs = "\n".join(dict.fromkeys(line for line in lines if len(line.split()) > 3))
    return paragraphs if len(paragraphs.split()) > 1.3 * len(article.split()) else article


def page_text(url: str) -> tuple[str, str]:
    check_url(url)
    if not allowed_by_robots(url):
        raise SourceError("the site asks automated tools not to read this page")
    body, kind, final = get(url)
    if "pdf" in kind or body[:5] == b"%PDF-":
        from pypdf import PdfReader
        return "\n\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages), final
    if "html" not in kind and "text/plain" not in kind:
        raise SourceError(f"unsupported content: {kind or 'unknown'}")
    if "text/plain" in kind:
        return body.decode("utf-8", "replace"), final
    return html_text(body), final


def key_of(source: dict) -> str:
    return source.get("local_file") or urldefrag(source["url"])[0].rstrip("/")


def read_source(source: dict, folder: Path) -> dict:
    result = {k: source.get(k, "") for k in ("url", "title", "publisher", "published", "type")}
    result |= {"key": key_of(source), "supplied": bool(source.get("supplied")),
               "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        local = source.get("local_file") or source.get("attached")
        if local:
            if source.get("attached"):
                result["attached"] = source["attached"]
            path = (folder / local).resolve()
            if not path.is_relative_to(folder.resolve()):
                raise SourceError("file is outside the campaign folder")
            text = file_text(path)
        else:
            text, result["final_url"] = page_text(source["url"])
        words = len(text.split())
        if words < MIN_WORDS and not (source.get("supplied") or local):
            raise SourceError(f"only {words} words of readable text")
        if not words:
            raise SourceError("no readable text")
        return result | {"status": "ok", "words": words, "text": text}
    except Exception as error:  # one bad source must not stop the others
        message = str(error) if isinstance(error, SourceError) else f"{type(error).__name__}: {error}"
        return result | {"status": "failed", "error": message[:200]}


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_id")
    parser.add_argument("--supply", nargs=2, metavar=("SOURCE_ID", "FILE"), action="append",
                        default=[], help="attach a downloaded file to a source")
    parser.add_argument("--refresh", metavar="SOURCE_ID", action="append", default=[],
                        help="fetch a source again; the old text is kept as .previous")
    args = parser.parse_args()
    folder = campaign_dir(args.campaign_id)
    wanted = {}
    for name in ("supplied", "evidence"):
        for source in read_json(folder / "research" / f"{name}.json", {"sources": []})["sources"]:
            if source.get("url") or source.get("local_file"):
                wanted.setdefault(key_of(source), source)
    index = {item["key"]: item for item in read_json(folder / "sources" / "index.json", [])}
    by_id = {item["id"]: item for item in index.values()}
    for source_id, name in args.supply:
        path = Path(name)
        if source_id not in by_id or path.suffix.lower() not in FILE_TYPES or not path.is_file():
            raise SystemExit(f"Cannot attach {name} to {source_id}")
        target = folder / "sources" / "supplied" / f"{source_id}{path.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        by_id[source_id] |= {"attached": target.relative_to(folder).as_posix(), "status": "attached"}
    for source_id in args.refresh:
        if source_id not in by_id:
            raise SystemExit(f"Unknown source: {source_id}")
        by_id[source_id]["status"] = "refresh"
    for key, item in index.items():
        if key in wanted and item.get("attached"):
            wanted[key] = wanted[key] | {"attached": item["attached"]}
    todo = [source for key, source in wanted.items()
            if index.get(key, {}).get("status") != "ok"
            or not (folder / "sources" / f"{index[key]['id']}.txt").exists()]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda source: read_source(source, folder), todo))
    number = max((int(item["id"][1:]) for item in index.values()), default=0)
    for result in results:
        old = index.get(result["key"])
        if not old:
            number += 1
        source_id = old["id"] if old else f"S{number:02d}"
        text = result.pop("text", None)
        if text is not None:
            path = folder / "sources" / f"{source_id}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                shutil.copyfile(path, path.with_suffix(".previous"))
            path.write_text(text, encoding="utf-8")
            result["sha256"] = hashlib.sha256(text.encode()).hexdigest()
        index[result["key"]] = {"id": source_id} | result
    items = sorted(index.values(), key=lambda item: int(item["id"][1:]))
    write_json(folder / "sources" / "index.json", items)
    good = [item for item in items if item["status"] == "ok"]
    for item in items:
        note = f"{item['words']} words" if item["status"] == "ok" else f"FAILED: {item['error']}"
        print(f"{item['id']}  {note}  {item['publisher']}  {item['key']}")
    print(f"{len(good)} of {len(items)} sources readable")
    Tracker(DB_PATH).log(folder.name, "fetch sources", "ok" if good else "failed",
                         f"{len(good)} of {len(items)} readable")
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    main()
