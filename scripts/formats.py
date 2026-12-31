"""Turn approved Markdown into the format each platform accepts. Wording never changes."""
from __future__ import annotations

import re

from markdown import markdown

from drafts import FIRST_COMMENT, LINK

PREVIEW = re.compile(r"\s*<!-- preview: (.*?) -->\s*")
TABLE = re.compile(r"(?m)^\|.+\|[ \t]*\n\|[ \t:|-]+\|[ \t]*\n(?:\|.+\|[ \t]*(?:\n|$))+")


def linkedin_parts(body: str) -> tuple[str, str]:
    """The post and its first comment, as plain text."""
    post, _, comment = body.partition(FIRST_COMMENT)
    return post.strip(), LINK.sub(r"\1: \2", comment).strip()


def table_as_list(match: re.Match) -> str:
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in match[0].strip().splitlines()]
    heads = rows[0]
    items = [f"- **{row[0]}.** " + "; ".join(f"{head}: {cell}" for head, cell in zip(heads[1:], row[1:]))
             for row in rows[2:]]
    return "\n".join(items) + "\n"


def to_html(body: str, tables: bool = True) -> str:
    """Convert to HTML. Any raw HTML in the text is shown as text, not run."""
    if not tables:
        body = TABLE.sub(table_as_list, body)
    return markdown(body.replace("&", "&amp;").replace("<", "&lt;"),
                    extensions=["tables", "sane_lists"])


def article_page(title: str, body: str, tables: bool) -> str:
    """A page to open in a browser and copy into Medium or Substack with its formatting."""
    heading = title.replace("&", "&amp;").replace("<", "&lt;")
    return (f'<!doctype html><html lang="en-GB"><meta charset="utf-8"><title>{heading}</title>'
            "<style>body{max-width:680px;margin:3rem auto;padding:0 1rem;font:18px/1.6 Georgia,serif}"
            "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px}</style>"
            f"<body><h1>{heading}</h1>\n{to_html(body, tables)}\n</body></html>")


def newsletter_email(body: str, sender_name: str, sender_email: str) -> tuple[str, str]:
    """The preview line and the full email.

    Brevo fills in the unsubscribe link. Without a sender address the email is for sending by hand, so it has none.
    """
    match = PREVIEW.match(body)
    preview, text = (match[1], body[match.end():]) if match else ("", body)
    if "{{" in text or "{%" in text:
        raise ValueError("The text contains template code such as {{ }}, which Brevo would run")
    footer = " · ".join(filter(None, (sender_name, sender_email))).replace("&", "&amp;").replace("<", "&lt;")
    leave = '<br><a href="{{ unsubscribe }}">Unsubscribe</a>' if sender_email else ""
    return preview, (
        '<!doctype html><html lang="en-GB"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"></head>'
        '<body style="margin:0;background:#f4f6fb">'
        '<div style="max-width:600px;margin:0 auto;padding:24px;background:#fff;color:#0f1b3d;'
        'font:16px/1.6 Inter,Arial,sans-serif">'
        f"{to_html(text)}"
        f'<p style="font-size:13px;color:#5b6478">Sent by {footer}{leave}</p></div></body></html>')
