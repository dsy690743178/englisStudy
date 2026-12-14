"""Inject the curated exam-only recognition words into index.html.

    python tools/build/build_exam.py --report    # preview only, changes nothing
    python tools/build/build_exam.py --inject    # rewrite EXAM_DSL in index.html

The input is hand-curated, not generated: tools/build/curated/exam_pilot.txt.
Each line is ``age|word|chinese-label|tags``. The tags are documentation only.

These words are recognition-only: they become ``meaning`` questions whose English
word is the prompt and whose answer is one of four Chinese labels. They never
enter the typed spelling or sentence bank, so a learner is never asked to spell
them. The build injects the compact DSL; the app parses it at load.
"""
from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
CURATED = ROOT / "tools" / "build" / "curated" / "exam_pilot.txt"

WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*\Z")
DSL_SEPARATORS = re.compile(r"[|;~]")


def load_dsl_object(name: str, html: str):
    pattern = r"  var " + name + r" = (\{.*?\n  \});"
    match = re.search(pattern, html, re.S)
    if not match:
        raise SystemExit("could not find %s in %s" % (name, INDEX))
    return ast.literal_eval(match.group(1))


def bank_direct_words(html: str) -> set[str]:
    """Words the learner is already asked to produce in the typed bank."""
    emoji = load_dsl_object("EMOJI_DSL", html)
    spell = load_dsl_object("SPELL_DSL", html)
    words: set[str] = set()
    for stage in emoji.values():
        for entry in stage.split(";"):
            word = entry.split("|")[0].strip().lower()
            if word:
                words.add(word)
    for stage in spell.values():
        for entry in stage.split(";"):
            parts = entry.split("|")
            if len(parts) < 2:
                continue
            answer = parts[1].split("~")[0].strip().lower()
            if WORD_RE.fullmatch(answer):
                words.add(answer)
    return words


def read_curated() -> list[tuple[int, str, str]]:
    if not CURATED.is_file():
        raise SystemExit("missing curated file: %s" % CURATED)
    entries: list[tuple[int, str, str]] = []
    words = set()
    labels = set()
    for line_no, raw in enumerate(CURATED.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) < 3:
            raise SystemExit("%s:%d: expected age|word|zh|tags" % (CURATED, line_no))
        try:
            age = int(parts[0])
        except ValueError:
            raise SystemExit("%s:%d: age is not a number" % (CURATED, line_no))
        word = parts[1].lower()
        zh = parts[2]
        if not 6 <= age <= 18:
            raise SystemExit("%s:%d: age %d is outside 6-18" % (CURATED, line_no, age))
        if not WORD_RE.fullmatch(word):
            raise SystemExit("%s:%d: %r is not a single English word" % (CURATED, line_no, word))
        if not zh or DSL_SEPARATORS.search(zh):
            raise SystemExit("%s:%d: bad Chinese label %r" % (CURATED, line_no, zh))
        if word in words:
            raise SystemExit("%s:%d: duplicate word %r" % (CURATED, line_no, word))
        if zh in labels:
            raise SystemExit("%s:%d: duplicate Chinese label %r" % (CURATED, line_no, zh))
        words.add(word)
        labels.add(zh)
        entries.append((age, word, zh))
    if not entries:
        raise SystemExit("%s has no entries" % CURATED)
    return entries


def render_block(entries: list[tuple[int, str, str]]) -> str:
    stages: dict[int, list[tuple[str, str]]] = {}
    for age, word, zh in entries:
        stages.setdefault(age, []).append((word, zh))
    lines = ["  var EXAM_DSL = {"]
    ordered = sorted(stages)
    for position, age in enumerate(ordered):
        text = ";".join("%s|%s" % (word, zh) for word, zh in stages[age])
        text = text.replace("\\", "\\\\").replace('"', '\\"')
        tail = "" if position == len(ordered) - 1 else ","
        lines.append('    %d: "%s"%s' % (age, text, tail))
    lines.append("  };")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="print what would change")
    parser.add_argument("--inject", action="store_true", help="write EXAM_DSL into index.html")
    args = parser.parse_args()
    if not args.report and not args.inject:
        parser.error("choose --report or --inject")

    html = INDEX.read_text(encoding="utf-8")
    entries = read_curated()
    bank = bank_direct_words(html)

    collisions = sorted({word for _age, word, _zh in entries} & bank)
    if collisions:
        raise SystemExit("exam words already in the typed bank: %s" % ", ".join(collisions))

    stages: dict[int, list[tuple[str, str]]] = {}
    for age, word, zh in entries:
        stages.setdefault(age, []).append((word, zh))
    print("exam words: %d across ages %s" % (
        len(entries), ", ".join(str(age) for age in sorted(stages))))
    for age in sorted(stages):
        words = stages[age]
        print("  age %-2d %2d words: %s" % (
            age, len(words), ", ".join(word for word, _zh in words)))

    if args.inject:
        pattern = re.compile(r"  var EXAM_DSL = \{.*?\n  \};\n", re.S)
        if not pattern.search(html):
            raise SystemExit("could not find EXAM_DSL in %s" % INDEX)
        updated = pattern.sub(lambda _match: render_block(entries), html, count=1)
        INDEX.write_text(updated, encoding="utf-8")
        print("index.html updated (%d bytes)" % len(updated.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
