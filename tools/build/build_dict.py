"""Build the built-in definition library from ECDICT.

    python tools/build/build_dict.py --report    # preview what would change
    python tools/build/build_dict.py --inject    # rewrite LOCAL_DICT_DSL in index.html and lookup.html

The app shows a definition card after a correct Study answer and offers a free
word lookup. The online path (https://api.dictionaryapi.dev) is unstable from
mainland China and its coverage has holes - a lookup of `look` comes back 404 -
so the words a learner is most likely to ask for are pre-extracted from ECDICT
at build time and frozen into the app: every word the bank can look up (emoji
words and single-word spelling answers) plus the most frequent English words. A
lookup hits the built-in library first and costs no request; the online path
stays behind it as a fallback for words the library does not know. The same
block is written into both pages that look words up - index.html and
lookup.html - so the two can never disagree.

ECDICT (https://github.com/skywind3000/ECDICT, MIT) is fetched with
    python tools/build/fetch.py --with-ecdict
into tools/build/cache/ecdict.csv. Nothing in tools/build/cache is committed.

The output is one entry per covered word:
    word|phonetic|pos|simple english definition|chinese translation|exam tags|collocations|example|example translation
Optional fields are omitted when unavailable. `~` never appears inside a field
because the build strips it (and `;`, `|`) from the text, so the runtime parser
can split safely. Collocations are human-curated; examples come from Tatoeba.
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import sys

import examples

# The phonetics carry IPA characters that a Windows console cannot print in its
# default code page; the build itself must never die on a print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

BUILD = pathlib.Path(__file__).resolve().parent
CACHE = BUILD / "cache"
INDEX = BUILD.parent.parent / "index.html"
LOOKUP = BUILD.parent.parent / "lookup.html"

# Display priority for the ECDICT exam tags; only the first few are kept.
TAG_ORDER = ["zk", "gk", "cet4", "cet6", "ky", "toefl", "ielts", "gre"]
TAG_MAX = 4
EN_MAX = 160
ZH_MAX = 64
# ECDICT uses cross-reference text instead of a Chinese gloss for these words.
TRANSLATION_OVERRIDES = {
    "haven't": "没有（have not）",
    "urgh": "（表示烦躁、不快）",
}

# The most frequent English words are frozen in as well, so the lookup page
# answers a common word offline instead of leaning on an upstream that has
# holes. This rank window adds about 12,000 entries (roughly 1.2 MB raw); bank
# words are always included even when ECDICT gives them no frequency rank.
HIGH_FREQ_COUNT = 12000

WORD_RE = re.compile(r"[a-z'-]+")

LOCAL_BLOCK = re.compile(r'  var LOCAL_DICT_DSL = ".*?";\n', re.S)


def parse_lookup_words(html: str) -> "dict[str, str]":
    """The words the app would look up online, with the question type that owns them.

    This mirrors definitionWord() in the app: emoji questions look up their word,
    spelling and meaning questions their answer; only single words of [a-z'-]
    qualify, so phrases like "the whole body" and anything with digits are left out.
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
    for stage in dsl_values("EXAM_DSL"):
        for entry in stage.split(";"):
            word = entry.split("|")[0].strip().lower()
            if word:
                words.setdefault(word, "meaning")
    return {word: kind for word, kind in words.items() if re.fullmatch(r"[a-z'-]+", word)}


def best_rank(row: dict) -> int:
    """ECDICT carries two frequency orders (frq, bnc); the better rank wins."""
    best = 0
    for key in ("frq", "bnc"):
        try:
            value = int(str(row.get(key) or "0").strip() or 0)
        except ValueError:
            value = 0
        if value > 0 and (best == 0 or value < best):
            best = value
    return best


def load_ecdict_rows(words: "dict[str, str]",
                     high_freq_count: int) -> "tuple[dict[str, dict], list[str]]":
    """Scan the ECDICT csv once: the bank's rows plus the most frequent words.

    A frequent word is kept only while its rank is inside the wanted window, so
    the scan retains at most the requested number of frequent rows plus the bank.
    """
    source = CACHE / "ecdict.csv"
    if not source.is_file():
        raise SystemExit("cache/ecdict.csv is missing - run: python tools/build/fetch.py --with-ecdict")
    wanted = set(words)
    rows: "dict[str, dict]" = {}
    ranks: "dict[str, int]" = {}
    with source.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            word = (row.get("word") or "").strip().lower()
            if not WORD_RE.fullmatch(word):
                continue
            if word in wanted and word not in rows:
                rows[word] = row
            rank = best_rank(row)
            if 0 < rank <= high_freq_count:
                if word not in ranks or rank < ranks[word]:
                    ranks[word] = rank
                if word not in rows:
                    rows[word] = row
    ordered = sorted(ranks.items(), key=lambda item: (item[1], item[0]))
    return rows, [word for word, _rank in ordered[:high_freq_count]]


def clean_field(text: str, limit: int) -> str:
    """One field of the DSL: no separator characters, no runaway length."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # ECDICT writes the schwa with the Cyrillic homoglyph; show real IPA.
    text = text.replace("\u04d9", "\u0259")
    text = text.replace("|", "/").replace("~", "-").replace(";", ",").replace('"', "")
    text = re.sub(r"\\[rn]", " ", text)
    return re.sub(r"\s+", " ", text)[:limit].strip()


def first_sense(block: str, limit: int) -> str:
    """ECDICT separates senses with a literal backslash-n inside one csv field;
    the card shows the first one."""
    senses = re.split(r"\\n|\n", str(block or ""))
    for line in senses:
        line = line.strip()
        if line:
            return clean_field(line, limit)
    return ""


def simple_sense(text: str, pos: str) -> str:
    """Keep the first dictionary sense readable without inventing a new meaning."""
    text = re.sub(r"^(?:(?:n|v|vt|vi|a|adj|adv|ad|prep|conj|pron|det|num|int)\.\s*)+", "", text, flags=re.I)
    text = re.sub(r"\((?:sb|sth|one's|oneself|sb's|sth's)(?:[^)]*)\)", "", text, flags=re.I)
    text = re.split(r"\s+[—–]\s+|\s+-\s+", text, maxsplit=1)[0]
    if pos.lower().startswith("v") and text.startswith("to "):
        text = text[3:]
    if len(text) > 110:
        shortened = text[:110].rsplit(" ", 1)[0]
        text = shortened if len(shortened) >= 70 else text[:110]
    return clean_field(text, EN_MAX)


def clean_gloss(text: str) -> str:
    text = re.sub(r"^(?:(?:n|v|vt|vi|a|adj|adv|ad|prep|conj|pron|det|num|int)\.\s*)+", "", text, flags=re.I)
    return clean_field(text, ZH_MAX)


def load_collocations() -> "dict[str, list[str]]":
    """Human-reviewed phrases; an absent word simply has no collocation row."""
    path = BUILD / "curated" / "collocations.txt"
    table: "dict[str, list[str]]" = {}
    if not path.is_file():
        return table
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, separator, phrases = line.partition("|")
        word = word.strip().lower()
        if not separator or not WORD_RE.fullmatch(word):
            raise SystemExit("invalid collocation row: %s" % line)
        cleaned = []
        for phrase in phrases.split("~"):
            phrase = clean_field(phrase, 48)
            if phrase and phrase not in cleaned:
                cleaned.append(phrase)
        if cleaned:
            table[word] = cleaned[:3]
    return table


def load_simple_definitions() -> "dict[str, str]":
    path = BUILD / "curated" / "simple_definitions.txt"
    table: "dict[str, str]" = {}
    if not path.is_file():
        return table
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, separator, definition = line.partition("|")
        word = word.strip().lower()
        if not separator or not WORD_RE.fullmatch(word) or not definition.strip():
            raise SystemExit("invalid simple-definition row: %s" % line)
        table[word] = clean_field(definition, EN_MAX)
    return table


def entry_pos(row: dict) -> str:
    """The pos column holds slash-separated tags like `n/v` - keep their order."""
    return clean_field(row.get("pos") or "", 24)


def build_entries(words: "dict[str, str]", rows: "dict[str, dict]",
                  collocations: "dict[str, list[str]]",
                  simple_definitions: "dict[str, str]") -> "list[str]":
    entries = []
    missing = []
    for word in sorted(words):
        row = rows.get(word)
        if not row:
            missing.append(word)
            continue
        pos = entry_pos(row)
        definition = simple_definitions.get(word) or simple_sense(
            first_sense(row.get("definition"), EN_MAX), pos)
        translation = clean_gloss(TRANSLATION_OVERRIDES.get(word)
                                  or first_sense(row.get("translation"), ZH_MAX))
        if not definition and not translation:
            missing.append(word)
            continue
        tags = [tag for tag in TAG_ORDER
                if tag in re.split(r"\s+", str(row.get("tag") or "").strip())][:TAG_MAX]
        fields = [
            word,
            clean_field(row.get("phonetic"), 40),
            pos,
            definition,
            translation,
            " ".join(tags),
            ",".join(collocations.get(word, [])),
        ]
        while len(fields) > 2 and not fields[-1]:
            fields.pop()
        entries.append("|".join(fields))
    return entries


def attach_examples(entries: "list[str]", finder: examples.Examples) -> "list[str]":
    """Append one short bilingual example when the corpus has a usable one."""
    enriched = []
    found = 0
    for entry in entries:
        fields = entry.split("|")
        while len(fields) < 7:
            fields.append("")
        sentence, translation = finder.find(fields[0])
        if sentence:
            fields.extend([clean_field(sentence, 140), clean_field(translation, 140)])
            found += 1
        enriched.append("|".join(fields))
    print("dictionary examples: %d / %d" % (found, len(entries)))
    return enriched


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
    print("bank lookup words: %d (emoji %d, spell %d)" % (
        len(words), sum(1 for k in words.values() if k == "emoji"),
        sum(1 for k in words.values() if k == "spell")))

    rows, high_freq = load_ecdict_rows(words, HIGH_FREQ_COUNT)
    print("frequent words: %d (%d new)" % (
        len(high_freq), sum(1 for word in high_freq if word not in words)))

    library = dict(words)
    for word in high_freq:
        library.setdefault(word, "frequent")

    collocations = load_collocations()
    simple_definitions = load_simple_definitions()
    entries = build_entries(library, rows, collocations, simple_definitions)
    covered = len(entries)
    print("library entries: %d / %d (%.0f%% coverage)" % (
        covered, len(library), covered * 100.0 / len(library)))
    covered_words = {entry.split("|", 1)[0] for entry in entries}
    print("curated collocations: %d / %d" % (
        sum(1 for word in collocations if word in covered_words), len(collocations)))
    print("simple definitions: %d / %d" % (
        sum(1 for word in simple_definitions if word in covered_words), len(simple_definitions)))
    finder = examples.Examples(CACHE, covered_words)
    entries = attach_examples(entries, finder)
    with_chinese = sum(1 for entry in entries
                       if len(entry.split("|")) > 4
                       and re.search(r"[\u4e00-\u9fff]", entry.split("|")[4]))
    print("with Chinese gloss: %d / %d (%.0f%%)" % (
        with_chinese, covered, with_chinese * 100.0 / covered))
    not_covered = sorted(set(library) - covered_words)
    if not_covered:
        print("no ECDICT row for %d words: %s%s" % (
            len(not_covered), ", ".join(not_covered[:20]),
            " ..." if len(not_covered) > 20 else ""))
    for probe in ("look", "the", "serendipity"):
        print("  probe %-12s %s" % (probe, "in library" if probe in covered_words else "NOT in library"))

    payload = render_block(entries)
    print("library size: %.1f KB raw" % (len(payload) / 1024))
    for entry in entries[:5]:
        print("  sample: %s" % entry[:150])

    if args.inject:
        INDEX.write_text(inject(html, entries), encoding="utf-8")
        print("index.html updated")
        lookup_html = LOOKUP.read_text(encoding="utf-8")
        LOOKUP.write_text(inject(lookup_html, entries), encoding="utf-8")
        print("lookup.html updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
