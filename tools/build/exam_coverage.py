"""Coverage report for the Guangdong degree-English vocabulary pilot.

Uses ECDICT's zk/gk/cet4 tags as a syllabus substitute and compares them
against the words already practised directly in the app's bank.

    python tools/build/exam_coverage.py

Outputs a short report plus the top 100 missing candidates to stdout.
"""
from __future__ import annotations

import ast
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dict  # noqa: E402
import sources  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
CACHE = ROOT / "tools" / "build" / "cache"

WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*")

# Closed-class words carry grammar, not a meaning worth a multiple-choice
# label. ECDICT has no usable POS column, so a standard stopword list plus a
# modal list is the filter.
STOPWORDS = set("""
a an the and but or if because as until while of at by for with about
against between into through during before after above below to from up down
in out on off over under again further then once here there when where why how
all any both each few more most other some such no nor not only own same so
than too very can will just should now
i me my myself we our ours ourselves you your yours yourself yourselves
he him his himself she her hers herself it its itself they them their theirs
themselves what which who whom this that these those am is are was were be
been being have has had having do does did doing
could would may might must shall ought
one three hundred thousand million billion
american britain british england english london christ christian christmas
bible marxist negro
""".split())

# Proper nouns and calendar/number words are not exam vocabulary even though
# WordNet lists them as nouns. Months, countries, nationalities, continents,
# royalty and spelled-out numbers all leak past the POS filter without this.
PROPER_NOUNS = set("""
january february march april june july august september october november december
america american china chinese britain british england english france french
germany german japan japanese india indian russia russian italy italian spain
spanish portugal portuguese greece greek rome roman egypt egyptian africa african
asia asian europe european australia australian canada canadian korea korean
brazil brazilian mexico mexican arab arabia arabic israel israeli turkey turkish
london paris berlin moscow
king queen prince princess duke duchess emperor empress tsar
eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen
twenty thirty forty fifty sixty seventy eighty ninety
monday tuesday wednesday thursday friday saturday sunday
catholic jewish muslim islam buddhist hindu protestant jesus
scotland scottish ireland irish wales welsh dutch swiss
""".split())

MIN_RANK = 150


def content_parts(wordnet: sources.WordNet, word: str) -> set[str]:
    """WordNet parts of speech, keeping nouns, verbs and adjectives only."""
    return {part for part in ("noun", "verb", "adj") if wordnet.has(word, part)}


def pilot_gloss(row: dict) -> str:
    """One short Chinese label for a pilot question, or '' if unusable.

    Takes the first usable sense, which is the primary meaning. Single-character
    labels (点/线/人) are kept: skipping them used to push polysemous words onto a
    wrong longer segment (点 -> 小数点, 线 -> 电线). Segments still carrying a
    bracket or a space (委托(托付, 计] 因特网) are rejected outright.
    """
    raw = first_zh(row)
    for part in re.split(r"[，,；;、/]", raw):
        part = part.strip(" .()（）[]【】")
        part = re.sub(r"^(?:[a-z]+\.\s*)+", "", part, flags=re.I).strip()
        if not part or len(part) > 8:
            continue
        if "..." in part or "…" in part:
            continue
        if re.search(r"[A-Za-z]{2,}", part):
            continue
        if re.search(r"[()\[\]（）【】\s]", part):
            continue
        return part
    return ""


def load_dsl_object(name: str, html: str):
    pattern = r"  var " + name + r" = (\{.*?\n  \});"
    match = re.search(pattern, html, re.S)
    if not match:
        raise SystemExit("could not find %s in %s" % (name, INDEX))
    return ast.literal_eval(match.group(1))


def bank_direct_words(html: str) -> set[str]:
    """Words the user has already been asked to produce directly."""
    emoji = load_dsl_object("EMOJI_DSL", html)
    spell = load_dsl_object("SPELL_DSL", html)
    words: set[str] = set()
    for stage in emoji.values():
        for entry in stage.split(";"):
            w = entry.split("|")[0].strip().lower()
            if w:
                words.add(w)
    for stage in spell.values():
        for entry in stage.split(";"):
            parts = entry.split("|")
            if len(parts) < 2:
                continue
            answer = parts[1].split("~")[0].strip().lower()
            if WORD_RE.fullmatch(answer):
                words.add(answer)
    return words


def proxy_words() -> dict[str, dict]:
    """ECDICT rows tagged zk/gk/cet4, keyed by lowercase word."""
    source = CACHE / "ecdict.csv"
    if not source.is_file():
        raise SystemExit("cache/ecdict.csv missing - run: python tools/build/fetch.py --with-ecdict")
    rows: dict[str, dict] = {}
    with source.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            tags = set((row.get("tag") or "").split())
            if not (tags & {"zk", "gk", "cet4"}):
                continue
            word = (row.get("word") or "").strip().lower()
            if not WORD_RE.fullmatch(word):
                continue
            if word in rows:
                continue
            rows[word] = row
    return rows


def best_rank(row: dict) -> int:
    best = 0
    for key in ("frq", "bnc"):
        try:
            value = int(str(row.get(key) or "0").strip() or 0)
        except ValueError:
            value = 0
        if value > 0 and (best == 0 or value < best):
            best = value
    return best


def first_zh(row: dict) -> str:
    return build_dict.clean_gloss(build_dict.first_sense(row.get("translation") or "", build_dict.ZH_MAX))


def main() -> int:
    html = INDEX.read_text(encoding="utf-8")
    bank = bank_direct_words(html)
    proxy = proxy_words()
    covered = set(proxy) & bank
    missing = {w: r for w, r in proxy.items() if w not in bank}
    wordnet = sources.WordNet()

    usable: list[tuple[int, str, dict, str]] = []
    for word, row in missing.items():
        if word in STOPWORDS or word in PROPER_NOUNS or len(word) < 3:
            continue
        rank = best_rank(row)
        if rank < MIN_RANK:
            continue
        if not content_parts(wordnet, word):
            continue
        zh = pilot_gloss(row)
        if not zh:
            continue
        usable.append((rank, word, row, zh))
    usable.sort(key=lambda item: (item[0], item[1]))

    lines = []
    lines.append("=== Guangdong degree-English vocabulary coverage (ECDICT substitute) ===\n")
    lines.append("Proxy words (zk + gk + cet4): %d" % len(proxy))
    lines.append("Already in bank as direct targets: %d" % len(bank))
    lines.append("Covered by direct targets: %d (%.1f%%)" % (len(covered), 100 * len(covered) / len(proxy)))
    lines.append("Missing: %d" % len(missing))
    lines.append("Missing content words with usable gloss: %d\n" % len(usable))
    lines.append("Top 150 missing content-word candidates (rank >= %d):" % MIN_RANK)
    for rank, word, row, zh in usable[:150]:
        tags = " ".join(t for t in build_dict.TAG_ORDER if t in (row.get("tag") or "").split())
        lines.append("  %-18s rank=%-5s tags=%-12s %s" % (
            word, str(rank) if rank < 999_999 else "-", tags, zh))

    report = "\n".join(lines)
    print(report)
    out = CACHE / "exam_coverage_report.txt"
    out.write_text(report, encoding="utf-8")
    print("\n(report also written to %s)" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
