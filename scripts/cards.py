"""Draw a LinkedIn carousel from campaigns/<id>/visuals/carousel.json.

python scripts/cards.py <campaign ID>

It writes numbered slides, carousel.pdf to upload and preview.png to look at. Text that doesn't fit, or a
number that isn't in the fact bank, stops it. The slide types are described in .claude/agents/designer.md.
"""
from __future__ import annotations

import project_python  # noqa: F401  (must come first)
import argparse
import json
import sys
from importlib.util import find_spec
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import DB_PATH, ROOT, campaign_dir, read_json, use_utf8
from drafts import fact_text
from tracker import Tracker, TrackerError
from verify_claims import digits, numbers

W, H, M, S = 1080, 1350, 92, 2  # size and margin in LinkedIn pixels; drawn at double size for smooth edges
FONTS = {"regular": ("sans", "Regular"), "bold": ("sans", "Semibold"), "serif": ("serif", "It")}


class Bad(Exception):
    pass


def font(style: str, size: int):
    family, weight = FONTS[style]
    folder = Path(find_spec(f"font_source_{family}_pro").submodule_search_locations[0]) / "files"
    return ImageFont.truetype(str(folder / f"Source{family.capitalize()}Pro-{weight}.ttf"), round(size * S))


class Slide:
    def __init__(self, theme: dict, dark: bool):
        self.c = theme
        self.back = theme["ink"] if dark else theme["paper"]
        self.front = theme["paper"] if dark else theme["ink"]
        self.quiet = theme["sand"] if dark else theme["muted"]
        self.em = theme["accent"] if dark else theme["accent_text"]
        self.image = Image.new("RGB", (W * S, H * S), self.back)
        self.draw = ImageDraw.Draw(self.image)

    def box(self, x, y, w, h, fill=None, outline=None, r=28, width=3):
        self.draw.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], r * S, fill, outline, width * S)

    def line(self, points, fill, width=4):
        self.draw.line([(x * S, y * S) for x, y in points], fill, width * S)

    def wrap(self, text: str, width: int, size: int, style: str):
        """Lines of (word, style). *Starred words* are set in serif italic."""
        rows, row, used, starred = [], [], 0, False
        space = self.draw.textlength(" ", font(style, size)) / S
        for word in text.split():
            starred = starred or word.startswith("*")
            look = "serif" if starred else style
            ends = word.rstrip(".,?!:;").endswith("*")
            word = word.replace("*", "")
            length = self.draw.textlength(word, font(look, size)) / S
            if row and used + space + length > width:
                rows.append(row)
                row, used = [], 0
            used += (space if row else 0) + length
            if length > width:
                return None
            row.append((word, look))
            starred = starred and not ends
        return [*rows, row] if row else rows

    def text(self, text, x, y, w, h, size, style="regular", fill=None, smallest=None, leading=1.22, middle=False):
        """Write text in a box, shrinking it if needed. Returns where it ends."""
        smallest = smallest or max(32, round(size * 0.7))
        while size >= smallest:
            rows = self.wrap(text, w, size, style)
            if rows is not None and len(rows) * size * leading <= h:
                break
            size -= 2
        else:
            raise Bad(f"this text is too long: “{text[:70]}”")
        space = self.draw.textlength(" ", font(style, size)) / S
        y += (h - len(rows) * size * leading) / 2 if middle else 0
        for row in rows:
            left = x
            for word, look in row:
                self.draw.text((left * S, (y + size) * S), word, font=font(look, size), anchor="ls",
                               fill=(self.em if look == "serif" else fill or self.front))
                left += self.draw.textlength(word, font(look, size)) / S + space
            y += size * leading
        return y


# Each type gets a slide and its content, and may use the space from y=M to y=1210.

def cover(s, d):
    y = 210
    for i in range(3):  # three tools, with work left in the gaps
        x = M + i * 322
        s.box(x, y, 252, 168, s.c["accent"] if i == 1 else None, s.c["accent"] if i != 1 else None)
        if i < 2:
            for dot in range(3):
                s.box(x + 264 + dot * 18, y + 80, 9, 9, s.c["sand"], r=4)
    end = s.text(d["title"], M, 500, W - 2 * M, 460, 124, "bold", smallest=76, leading=1.05)
    s.text(d["subtitle"], M, end + 36, W - 2 * M, 1210 - end - 36, 48, fill=s.quiet, smallest=38)


def dots(s, d):
    """One hundred dots with some of them marked."""
    end = s.text(d["title"], M, M, W - 2 * M, 330, 74, "bold", smallest=54, leading=1.1)
    marked, size, gap = int(d["marked"]), 48, 18
    top = max(end + 50, 430)
    for i in range(100):
        x, y = M + (i % 10) * (size + gap), top + (i // 10) * (size + gap)
        s.box(x, y, size, size, s.c["ink"] if i < marked else s.c["accent"], r=24)
    left = M + 10 * (size + gap) + 22
    y = s.text(f"{marked}%", left, top - 14, W - M - left, 130, 104, "bold", leading=1)
    y = s.text(d["marked_label"], left, y + 14, W - M - left, 210, 36, smallest=32)
    y = s.text(f"{100 - marked}%", left, y + 40, W - M - left, 130, 90, "bold", s.em, leading=1)
    s.text(d["rest_label"], left, y + 14, W - M - left, 210, 36, smallest=32)


def steps(s, d):
    """What the tool does, then what people still do."""
    end = s.text(d["title"], M, M, W - 2 * M, 300, 74, "bold", smallest=54, leading=1.1)
    items, top = d["steps"], end + 50
    if not 2 <= len(items) <= 6:
        raise Bad("a steps slide needs 2 to 6 steps")
    gap = 26
    high = min(150, (1200 - top - gap * (len(items) - 1)) / len(items))
    for i, item in enumerate(items):
        y = top + i * (high + gap)
        tool = item["by"] == "tool"
        if i:
            s.line([(M + 60, y - gap), (M + 60, y)], s.c["muted"])
        s.box(M, y, W - 2 * M, high, s.c["accent"] if tool else s.c["sand"])
        s.text(item["text"], M + 40, y, 600, high, 44, "bold", smallest=34, middle=True)
        s.text("AI tool" if tool else "A person", W - M - 200, y, 170, high, 36, fill=s.c["muted"] if not tool
               else s.c["ink"], middle=True)


def bars(s, d):
    end = s.text(d["title"], M, M, W - 2 * M, 330, 74, "bold", smallest=54, leading=1.1)
    items = d["bars"]
    if not 2 <= len(items) <= 3:
        raise Bad("a bars slide needs 2 or 3 bars")
    room = (1200 - end - 40) / len(items)
    for i, item in enumerate(items):
        y = end + 50 + i * room
        fill = s.c["accent"] if i == 0 else s.c["ink"]
        s.text(f"{item['value']}%", M, y, 400, 130, 110, "bold", leading=1)
        s.box(M, y + 126, W - 2 * M, 52, s.c["sand"], r=26)
        s.box(M, y + 126, max(52, (W - 2 * M) * float(item["value"]) / 100), 52, fill, r=26)
        s.text(item["label"], M, y + 196, W - 2 * M, room - 210, 42, smallest=34)


def statement(s, d):
    end = s.text(d["title"], M, 200, W - 2 * M, 560, 96, "bold", smallest=66, leading=1.12)
    s.line([(M, end + 40), (M + 120, end + 40)], s.c["accent"], 8)
    s.text(d["text"], M, end + 80, W - 2 * M, 1200 - end - 80, 48, smallest=38, leading=1.32)


def numbered(s, d):
    end = s.text(d["title"], M, M, W - 2 * M, 330, 78, "bold", smallest=54, leading=1.1)
    items = d["items"]
    if not 2 <= len(items) <= 5:
        raise Bad("a list slide needs 2 to 5 items")
    room = min(270, (1200 - end - 60) / len(items))
    for i, item in enumerate(items, 1):
        y = end + 60 + (i - 1) * room
        s.box(M, y, 84, 84, s.c["accent"], r=42)
        size = font("bold", 46)
        s.draw.text(((M + 42) * S, (y + 42) * S), str(i), font=size, fill=s.c["ink"], anchor="mm")
        s.text(item, M + 124, y + 6, W - 2 * M - 124, room - 20, 54, smallest=36, leading=1.25)


def close(s, d):
    end = s.text(d["title"], M, 330, W - 2 * M, 600, 100, "bold", smallest=66, leading=1.12)
    s.text(d["text"], M, end + 50, W - 2 * M, 1200 - end - 50, 46, fill=s.quiet, smallest=36)


TYPES = {"cover": cover, "dots": dots, "steps": steps, "bars": bars, "statement": statement, "list": numbered,
         "close": close}


def unsupported(slides: list[dict], facts: list[dict]) -> list[str]:
    """Numbers on slides that no fact contains. 100 minus the marked dots is allowed: it is drawn, not claimed."""
    known = numbers(" ".join(fact_text(fact) for fact in facts))
    words = []
    for slide in slides:
        for key, value in slide.items():
            if key != "type":
                words.append(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    return sorted(n for n in numbers(" ".join(words)) - known if len(n) > 1)


def draw(folder: Path) -> Path:
    data = read_json(folder / "visuals" / "carousel.json")
    theme, slides = read_json(ROOT / "brain" / "theme.json"), data["slides"]
    if not 3 <= len(slides) <= 12:
        raise Bad("use 3 to 12 slides")
    if extra := unsupported(slides, read_json(folder / "fact_bank.json")["facts"]):
        raise Bad(f"these numbers are not in the fact bank: {', '.join(extra)}")
    images = []
    for number, content in enumerate(slides, 1):
        kind = content.get("type")
        if kind not in TYPES:
            raise Bad(f"slide {number}: the type must be one of {', '.join(TYPES)}")
        slide = Slide(theme, dark=kind in ("cover", "close"))
        try:
            TYPES[kind](slide, content)
            if note := content.get("note") or (f"Source: {content['source']}" if content.get("source") else ""):
                slide.text(note, M, 1236, 780, 70, 26, fill=slide.quiet, smallest=24)
            slide.draw.text(((W - M) * S, 1262 * S), f"{number} / {len(slides)}", font=font("regular", 28),
                            fill=slide.quiet, anchor="rs")
        except (Bad, KeyError) as error:
            raise Bad(f"slide {number} ({kind}): {f'{error} is missing' if isinstance(error, KeyError) else error}")
        images.append(slide.image.resize((W, H), Image.LANCZOS))
    out = folder / "ready" / "linkedin"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("slide-*.png"):
        old.unlink()
    for number, image in enumerate(images, 1):
        image.save(out / f"slide-{number:02d}.png", optimize=True)
    images[0].save(out / "carousel.pdf", save_all=True, append_images=images[1:], resolution=144, quality=95,
                   title=data.get("title", "Carousel"))
    small, gap, across = (405, 506), 24, 4
    down = -(-len(images) // across)
    sheet = Image.new("RGB", (across * (small[0] + gap) + gap, down * (small[1] + gap) + gap), theme["sand"])
    for i, image in enumerate(images):
        sheet.paste(image.resize(small, Image.LANCZOS),
                    (gap + i % across * (small[0] + gap), gap + i // across * (small[1] + gap)))
    sheet.save(folder / "visuals" / "preview.png", optimize=True)
    return out


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("campaign_id")
    folder = campaign_dir(parser.parse_args().campaign_id)
    try:
        asset = Tracker(DB_PATH).asset(f"{folder.name}-linkedin")
        if asset["approval_status"] == "Approved":
            sys.exit("STOPPED: the LinkedIn post is approved with its current visuals. To change them, a person must "
                     "withdraw that approval first: python scripts/chat.py reject")
    except TrackerError:
        pass  # not in the tracker yet
    try:
        out = draw(folder)
    except Bad as error:
        sys.exit(f"STOPPED: {error}")
    print(f"Slides and carousel.pdf are in {out.relative_to(folder.parent.parent).as_posix()}\n"
          f"Look at {(folder / 'visuals' / 'preview.png').relative_to(folder.parent.parent).as_posix()}")


if __name__ == "__main__":
    main()
