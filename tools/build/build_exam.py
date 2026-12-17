"""Inject the curated exam-only recognition words into index.html.

    python tools/build/build_exam.py --report    # preview only, changes nothing
    python tools/build/build_exam.py --inject    # rewrite EXAM_DSL in index.html

The frozen word list is tools/build/curated/exam_pilot.txt. Each line is
``age|word|chinese-label|tags``. The tags are documentation only.

To grow the list, ``--generate`` re-selects the highest-frequency missing words
from ECDICT and rewrites ``exam_pilot.txt``; labels already written there are
preserved (so hand fixes survive a re-run), ``curated/exam_exclusions.txt`` words
are never picked, and Chinese labels are kept globally unique. ``--report`` and
``--inject`` only ever read the frozen list, never the DSL, so the build stays
idempotent.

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
EXCLUSIONS = ROOT / "tools" / "build" / "curated" / "exam_exclusions.txt"

WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*\Z")
DSL_SEPARATORS = re.compile(r"[|;~]")

# Ages the exam words are spread across (recognition questions live at 12-18).
AGE_BANDS = list(range(12, 19))
DEFAULT_TARGET = 900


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


def read_exclusions() -> set[str]:
    if not EXCLUSIONS.is_file():
        return set()
    words = set()
    for raw in EXCLUSIONS.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        words.add(line.lower())
    return words


def norm_label(zh: str) -> str:
    """The dedupe key for a Chinese label: no whitespace, no trailing marks."""
    return re.sub(r"[\s.。．、,，;；:：!！?？~]+", "", zh)


def generate_entries(html: str, target: int) -> list[tuple[int, str, str, str]]:
    """Pick the highest-frequency missing words, newest labels auto-filled.

    Labels already present in ``exam_pilot.txt`` win over the auto gloss, so a
    hand fix survives every re-run. Words in ``exam_exclusions.txt`` are never
    picked. Labels stay globally unique because a recognition question whose
    label collides with another would offer two identical options.
    """
    import build_dict
    import exam_coverage as cov
    import sources

    bank = bank_direct_words(html)
    proxy = cov.proxy_words()
    missing = {w: r for w, r in proxy.items() if w not in bank}
    wordnet = sources.WordNet()

    candidates: list[tuple[int, str, dict, str]] = []
    for word, row in missing.items():
        if word in cov.STOPWORDS or word in cov.PROPER_NOUNS or len(word) < 3:
            continue
        rank = cov.best_rank(row)
        if rank < cov.MIN_RANK:
            continue
        if not cov.content_parts(wordnet, word):
            continue
        auto = cov.pilot_gloss(row)
        if not auto:
            continue
        candidates.append((rank, word, row, auto))
    candidates.sort(key=lambda item: (item[0], item[1]))

    preserved = {word: zh for _age, word, zh in read_curated()}
    exclusions = read_exclusions()
    used_labels: set[str] = set()
    picked: list[tuple[int, str, str, dict]] = []

    # Reserve the words already in the list first so their hand-picked labels are
    # never displaced by a higher-ranked auto label.
    reserved = set()
    for rank, word, row, auto in candidates:
        if word not in preserved or word in exclusions:
            continue
        zh = preserved[word]
        key = norm_label(zh)
        if not zh or key in used_labels:
            continue
        used_labels.add(key)
        picked.append((rank, word, zh, row))
        reserved.add(word)
        if len(picked) >= target:
            break

    for rank, word, row, auto in candidates:
        if word in reserved or word in exclusions or word in preserved:
            continue
        zh = auto
        key = norm_label(zh)
        if not zh or key in used_labels:
            continue
        used_labels.add(key)
        picked.append((rank, word, zh, row))
        if len(picked) >= target:
            break

    picked.sort(key=lambda item: (item[0], item[1]))

    def tags_of(row: dict) -> str:
        return " ".join(t for t in build_dict.TAG_ORDER
                        if t in (row.get("tag") or "").split())

    entries: list[tuple[int, str, str, str]] = []
    per_band = -(-len(picked) // len(AGE_BANDS))  # ceil division
    for index, (rank, word, zh, row) in enumerate(picked):
        age = AGE_BANDS[min(index // per_band, len(AGE_BANDS) - 1)]
        entries.append((age, word, zh, tags_of(row)))
    return entries


def write_curated(entries: list[tuple[int, str, str, str]]) -> None:
    lines = [
        "# Exam vocabulary: ECDICT zk/gk/cet4 missing from the direct bank.",
        "# Selected by frequency rank through build_exam.py --generate; labels are",
        "# unique and hand-fixable (edits here win over the auto gloss on re-runs).",
        "# Excluded words live in exam_exclusions.txt. Format: age|word|zh|tags",
    ]
    for age, word, zh, tags in entries:
        tail = ("|" + tags) if tags else ""
        lines.append("%d|%s|%s%s" % (age, word, zh, tail))
    CURATED.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="print what would change")
    parser.add_argument("--inject", action="store_true", help="write EXAM_DSL into index.html")
    parser.add_argument("--generate", action="store_true",
                        help="re-select exam_pilot.txt from ECDICT (labels already in the file win)")
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET,
                        help="how many words --generate should aim for (default %d)" % DEFAULT_TARGET)
    args = parser.parse_args()
    if not args.report and not args.inject and not args.generate:
        parser.error("choose --report, --inject or --generate")

    html = INDEX.read_text(encoding="utf-8")

    if args.generate:
        before = {word for _age, word, _zh in read_curated()} if CURATED.is_file() else set()
        entries = generate_entries(html, args.target)
        write_curated(entries)
        after = {word for _age, word, _zh, _t in entries}
        print("regenerated %s: %d words (%d kept, %d new)" % (
            CURATED.name, len(entries), len(after & before), len(after - before)))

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
        print("  age %-2d %3d words: %s" % (
            age, len(words), ", ".join(word for word, _zh in words[:8]) +
            (" ..." if len(words) > 8 else "")))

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
