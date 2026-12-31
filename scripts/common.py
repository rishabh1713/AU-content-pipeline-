"""Shared paths, file helpers and text extraction."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGNS = Path(os.environ.get("CONTENT_CAMPAIGNS_DIR", ROOT / "campaigns"))
DB_PATH = Path(os.environ.get("CONTENT_DB", ROOT / "data" / "tracker.db"))
FILE_TYPES = {".pdf", ".docx", ".txt", ".md"}


def use_utf8():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")


def campaign_dir(campaign_id: str) -> Path:
    path = CAMPAIGNS / campaign_id
    if path.parent != CAMPAIGNS or not (path / "input.json").is_file():
        sys.exit(f"Unknown campaign: {campaign_id}")
    return path


def read_json(path: Path, default=None):
    if not path.exists() and default is not None:
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        sys.exit(f"Missing file: {path}")
    except json.JSONDecodeError as error:
        sys.exit(f"Invalid JSON in {path}: {error}")


def write_json(path: Path, data):
    """Write through a temporary file so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def file_text(path: Path) -> str:
    kind = path.suffix.lower()
    if kind == ".pdf":
        from pypdf import PdfReader
        return "\n\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if kind == ".docx":
        from docx import Document
        document = Document(str(path))
        lines = [p.text for p in document.paragraphs]
        lines += [" | ".join(cell.text for cell in row.cells)
                  for table in document.tables for row in table.rows]
        return "\n".join(lines)
    if kind in FILE_TYPES:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    raise ValueError(f"Unsupported file type: {kind or 'none'}")
