"""Build and validate the inline picture word bank."""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
CURATED = ROOT / "tools" / "build" / "curated" / "pictures.txt"
AGES = range(1, 6)
PER_STAGE = 50
WORD_RE = re.compile(r"[a-z]+(?: [a-z]+)*")
THEME_RE = re.compile(r"[a-z]+(?: [a-z]+)*")
ICON_RE = re.compile(r"[a-z0-9-]+")
CODE_RE = re.compile(r"[0-9A-F]+(?: [0-9A-F]+)*")
BLOCK_RE = re.compile(r"  var EMOJI_DSL = \{.*?\r?\n  \};\r?\n", re.S)
ICON_COLLECTION = "https://api.iconify.design/collection?prefix=fluent-emoji"


def read_entries() -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for line_no, raw in enumerate(CURATED.read_bytes().decode("utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) != 6:
            raise SystemExit(f"{CURATED}:{line_no}: expected 6 fields, got {len(parts)}")
        age_text, theme, word, codes, icon, description = (part.strip() for part in parts)
        if not age_text.isdigit() or int(age_text) not in AGES:
            raise SystemExit(f"{CURATED}:{line_no}: invalid age {age_text!r}")
        if not THEME_RE.fullmatch(theme):
            raise SystemExit(f"{CURATED}:{line_no}: invalid theme {theme!r}")
        if not WORD_RE.fullmatch(word):
            raise SystemExit(f"{CURATED}:{line_no}: invalid word {word!r}")
        if not CODE_RE.fullmatch(codes):
            raise SystemExit(f"{CURATED}:{line_no}: invalid codepoints {codes!r}")
        points = [int(code, 16) for code in codes.split()]
        if any(point > 0x10FFFF or 0xD800 <= point <= 0xDFFF for point in points):
            raise SystemExit(f"{CURATED}:{line_no}: codepoints are not Unicode scalar values")
        if not ICON_RE.fullmatch(icon):
            raise SystemExit(f"{CURATED}:{line_no}: invalid icon name {icon!r}")
        if not description:
            raise SystemExit(f"{CURATED}:{line_no}: missing picture description")
        entries.append({
            "age": int(age_text),
            "theme": theme,
            "word": word,
            "codes": codes,
            "icon": icon,
            "description": description,
        })

    counts = collections.Counter(entry["age"] for entry in entries)
    for age in AGES:
        if counts[age] != PER_STAGE:
            raise SystemExit(f"age {age}: expected {PER_STAGE} pictures, got {counts[age]}")

    words: dict[str, int] = {}
    icons: dict[str, str] = {}
    glyphs: dict[tuple[int, str], str] = {}
    for entry in entries:
        age = int(entry["age"])
        word = str(entry["word"])
        icon = str(entry["icon"])
        glyph = " ".join(str(entry["codes"]).split())
        if word in words:
            raise SystemExit(f"duplicate word {word!r} at ages {words[word]} and {age}")
        words[word] = age
        if icon in icons:
            raise SystemExit(f"duplicate icon {icon!r} for {icons[icon]!r} and {word!r}")
        icons[icon] = word
        if (age, glyph) in glyphs:
            raise SystemExit(f"age {age}: {word!r} and {glyphs[(age, glyph)]!r} share a glyph")
        glyphs[(age, glyph)] = word
    return entries


def render_block(entries: list[dict[str, object]], newline: str = "\n") -> str:
    by_age: dict[int, list[dict[str, object]]] = {age: [] for age in AGES}
    for entry in entries:
        by_age[int(entry["age"])].append(entry)
    lines = ["  var EMOJI_DSL = {"]
    for position, age in enumerate(AGES):
        stage = ";".join(
            f"{entry['word']}|{entry['codes']}|{entry['icon']}" for entry in by_age[age])
        comma = "" if position == len(AGES) - 1 else ","
        lines.append(f'    {age}: "{stage}"{comma}')
    lines.append("  };")
    return newline.join(lines) + newline


def inject(html: str, entries: list[dict[str, object]]) -> str:
    if not BLOCK_RE.search(html):
        raise SystemExit("could not find EMOJI_DSL in index.html")
    newline = "\r\n" if "\r\n" in html else "\n"
    return BLOCK_RE.sub(lambda _match: render_block(entries, newline), html, count=1)


def check_icons(entries: list[dict[str, object]]) -> None:
    request = urllib.request.Request(
        ICON_COLLECTION, headers={"User-Agent": "EnglishLifeSimulator-Build/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        collection = json.load(response)
    available = set(collection.get("uncategorized", []))
    available.update(collection.get("aliases", {}))
    available.update(collection.get("hidden", []))
    missing = sorted({str(entry["icon"]) for entry in entries} - available)
    if missing:
        raise SystemExit("unknown Fluent Emoji icons: " + ", ".join(missing))
    print(f"verified {len(available)} Fluent Emoji icon names")


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--report", action="store_true", help="validate and report without writing")
    mode.add_argument("--inject", action="store_true", help="write EMOJI_DSL into index.html")
    parser.add_argument("--check-icons", action="store_true", help="verify names against Iconify")
    args = parser.parse_args()

    entries = read_entries()
    if args.check_icons:
        check_icons(entries)

    html = INDEX.read_bytes().decode("utf-8")
    block = render_block(entries, "\r\n" if "\r\n" in html else "\n")
    updated = inject(html, entries)
    counts = collections.Counter(entry["age"] for entry in entries)
    print("picture words: " + ", ".join(f"age {age}={counts[age]}" for age in AGES))
    print(f"total: {len(entries)}")
    print(f"curated source: {CURATED.stat().st_size} bytes")
    print(f"runtime block: {len(block.encode('utf-8'))} bytes")
    print(f"index delta: {len(updated.encode('utf-8')) - len(html.encode('utf-8')):+d} bytes")

    if args.inject:
        if updated == html:
            print("index.html already current")
        else:
            INDEX.write_bytes(updated.encode("utf-8"))
            print("index.html updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
