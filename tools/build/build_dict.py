"""Build the built-in definition library from ECDICT.

    python tools/build/build_dict.py --report    # preview what would change
    python tools/build/build_dict.py --inject    # rewrite LOCAL_DICT_DSL in index.html

The app shows a definition card after a correct Study answer. The online path
(https://api.dictionaryapi.dev) is unstable from mainland China, so the words a
learner can actually look up - emoji words and single-word spelling answers -
are pre-extracted from ECDICT at build time and frozen into the app. A lookup
hits the built-in library first and costs no request; the online path stays
behind it as a fallback for words the library does not know.

ECDICT (https://github.com/skywind3000/ECDICT, MIT) is fetched with
    python tools/build/fetch.py --with-ecdict
into tools/build/cache/ecdict.csv. Nothing in tools/build/cache is committed.

The output is one entry per lookup word:
    word|phonetic|pos|english definition|chinese translation|exam tags
`~` never appears inside a field because the build strips it (and `;`, `|`)
from the text, so the runtime parser can split safely.
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import sys

# The phonetics carry IPA characters that a Windows console cannot print in its
# default code page; the build itself must never die on a print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

BUILD = pathlib.Path(__file__).resolve().parent
CACHE = BUILD / "cache"
INDEX = BUILD.parent.parent / "index.html"

# Display priority for the ECDICT exam tags; only the first few are kept.
TAG_ORDER = ["zk", "gk", "cet4", "cet6", "ky", "toefl", "ielts", "gre"]
TAG_MAX = 4
EN_MAX = 160
ZH_MAX = 64

LOCAL_BLOCK = re.compile(r'  var LOCAL_DICT_DSL = ".*?";\n', re.S)


def parse_lookup_words(html: str) -> "dict[str, str]":
    """The words the app would look up online, with the question type that owns them.

    This mirrors definitionWord() in the app: emoji questions look up their word,
    spelling questions their answer; only single words of [a-z'-] qualify, so
    phrases like "the whole body" and anything with digits are left out.
    """
    def dsl_values(name: str) -> "list[str]":
        match = re.search(r"  var %s = \{(.*?)\n  \};" % name, html, re.S)
        if not match:
            raise SystemExit("could not find %s in index.html" % name)
        return [re.search(r'"(.*)"', line).group(1)
                for line in match.group(1).splitlines()
                if re.search(r'"(.*)"', line)]

    words: "dict[str, str]" = {}
    for stage in dsl_values("EMOJI_DSL"):
        for entry in stage.split(";"):
            entry = entry.strip()
            bar = entry.find("|")
            if bar < 1:
                continue
            words.setdefault(entry[:bar].strip().lower(), "emoji")
    for stage in dsl_values("SPELL_DSL"):
        for entry in stage.split(";"):
            parts = entry.strip().split("|")
            if len(parts) < 2:
                continue
            answer = parts[1].split("~")[0].strip().lower()
            words.setdefault(answer, "spell")
    return {word: kind for word, kind in words.items() if re.fullmatch(r"[a-z'-]+", word)}


def load_ecdict_rows(words: "dict[str, str]") -> "dict[str, dict]":
    """Scan the ECDICT csv once and keep only the rows the library needs."""
    source = CACHE / "ecdict.csv"
    if not source.is_file():
        raise SystemExit("cache/ecdict.csv is missing - run: python tools/build/fetch.py --with-ecdict")
    wanted = set(words)
    rows: "dict[str, dict]" = {}
    with source.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            word = (row.get("word") or "").strip().lower()
            if word in wanted and word not in rows:
                rows[word] = row
    return rows


def clean_field(text: str, limit: int) -> str:
    """One field of the DSL: no separator characters, no runaway length."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # ECDICT writes the schwa with the Cyrillic homoglyph; show real IPA.
    text = text.replace("\u04d9", "\u0259")
    text = text.replace("|", "/").replace("~", "-").replace(";", ",").replace('"', "")
    return text[:limit].strip()


def first_sense(block: str, limit: int) -> str:
    """ECDICT separates senses with a literal backslash-n inside one csv field;
    the card shows the first one."""
    senses = re.split(r"\\n|\n", str(block or ""))
    for line in senses:
        line = line.strip()
        if line:
            return clean_field(line, limit)
    return ""


def entry_pos(row: dict) -> str:
    """The pos column holds slash-separated tags like `n/v` - keep their order."""
    return clean_field(row.get("pos") or "", 24)


def build_entries(words: "dict[str, str]", rows: "dict[str, dict]") -> "list[str]":
    entries = []
    missing = []
    for word in sorted(words):
        row = rows.get(word)
        if not row:
            missing.append(word)
            continue
        definition = first_sense(row.get("definition"), EN_MAX)
        translation = first_sense(row.get("translation"), ZH_MAX)
        if not definition and not translation:
            missing.append(word)
            continue
        tags = [tag for tag in TAG_ORDER
                if tag in re.split(r"\s+", str(row.get("tag") or "").strip())][:TAG_MAX]
        fields = [
            word,
            clean_field(row.get("phonetic"), 40),
            entry_pos(row),
            definition,
            translation,
            " ".join(tags),
        ]
        while len(fields) > 2 and not fields[-1]:
            fields.pop()
        entries.append("|".join(fields))
    return entries


def render_block(entries: "list[str]") -> str:
    payload = ";".join(entries).replace('"', '\\"')
    return '  var LOCAL_DICT_DSL = "%s";\n' % payload


def inject(html: str, entries: "list[str]") -> str:
    if not LOCAL_BLOCK.search(html):
        raise SystemExit("could not find LOCAL_DICT_DSL in index.html")
    return LOCAL_BLOCK.sub(lambda _match: render_block(entries), html, count=1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", action="store_true", help="print what would change")
    parser.add_argument("--inject", action="store_true", help="write the library into index.html")
    args = parser.parse_args()
    if not args.report and not args.inject:
        parser.error("choose --report or --inject")

    html = INDEX.read_text(encoding="utf-8")
    words = parse_lookup_words(html)
    print("lookup words: %d (emoji %d, spell %d)" % (
        len(words), sum(1 for k in words.values() if k == "emoji"),
        sum(1 for k in words.values() if k == "spell")))

    rows = load_ecdict_rows(words)
    entries = build_entries(words, rows)
    covered = len(entries)
    print("library entries: %d / %d (%.0f%% coverage)" % (
        covered, len(words), covered * 100.0 / len(words)))
    covered_words = {entry.split("|", 1)[0] for entry in entries}
    not_covered = sorted(set(words) - covered_words)
    if not_covered:
        print("no ECDICT row for %d words: %s%s" % (
            len(not_covered), ", ".join(not_covered[:20]),
            " ..." if len(not_covered) > 20 else ""))

    payload = render_block(entries)
    print("library size: %.1f KB raw" % (len(payload) / 1024))
    for entry in entries[:5]:
        print("  sample: %s" % entry[:150])

    if args.inject:
        INDEX.write_text(inject(html, entries), encoding="utf-8")
        print("index.html updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
