"""Audit the built-in definition library after a build.

    python tools/build/dict_audit.py

LOCAL_DICT_DSL is written identically into lookup.html and index.html; this
reads it back and checks the entries against the ECDICT failure modes the
build rules are meant to fix:

    defects (must be 0 in the bank):
      zh_domain    Chinese gloss starts with a domain tag such as [计]
      en_marker    English definition keeps its WordNet/POS prefix (n / v / s. / r.)
      zh_pos       Chinese gloss keeps a POS abbreviation (abbr. / pl. / art. ...)
      zh_inflect   Chinese gloss carries an inflection note (…的复数形式)
      zh_no_cjk    Chinese gloss has no Chinese character at all
      en_alt       English definition is an archaic/variant pointer (Alt. of / pl. of)
      en_empty     no English definition at all
      pos_mismatch chosen Chinese and English lines are for different POS families

    review / informational:
      en_person    English definition is a person-name sense (kept only when the
      en_place     word has no other definition line - a proper-name fallback)
      en_years     English definition carries a year span
      zh_long      Chinese gloss longer than 40 characters (legitimate enumerations)

pos_mismatch and the fallback counts need cache/ecdict.csv; without it they are
skipped. The full report goes to tools/build/cache/dict_audit_report.txt.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOOKUP = ROOT / "lookup.html"
INDEX = ROOT / "index.html"
CACHE = ROOT / "tools" / "build" / "cache"
ECS = CACHE / "ecdict.csv"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dict  # noqa: E402

EN_MARKER = re.compile(r"^(n|v|s|r|j)\.?\s")
ZH_POS = re.compile(r"^(abbr|pl|art|aux|pref)\.\s")
ZH_INFLECT = re.compile(r"[（(]?[^（）(),，;；]*的(?:复数|过去式|过去分词|现在分词|第三人称)[^（）(),，;；]*[）)]?")
EN_PERSON = build_dict.EN_PERSON
EN_YEARS = re.compile(r"\((?:1[0-9]{3}|20[0-9]{2})\s*[-–]\s*(?:1[0-9]{3}|20[0-9]{2})\)|\(born\s+(?:in\s+)?\d{4}\)|\(died\s+")
EN_PLACE = build_dict.EN_PLACE
EN_ALT = re.compile(r"^(?:Alt\.|pl\.|imp\.)\s+of\b|^of\s+[A-Z]")
CJK = re.compile(r"[\u4e00-\u9fff]")
ZH_LONG = 40


def read_dsl(path: Path) -> str:
    match = re.search(r'  var LOCAL_DICT_DSL = "(.*?)";\n', path.read_text(encoding="utf-8"), re.S)
    if not match:
        raise SystemExit("could not find LOCAL_DICT_DSL in %s" % path)
    return match.group(1)


def load_entries() -> list[list[str]]:
    dsl = read_dsl(LOOKUP)
    if read_dsl(INDEX) != dsl:
        raise SystemExit("LOCAL_DICT_DSL differs between index.html and lookup.html")
    return [entry.split("|") for entry in dsl.split(";")]


def load_rows(words: set[str]) -> dict[str, dict]:
    if not ECS.is_file():
        return {}
    rows: dict[str, dict] = {}
    with ECS.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            word = (row.get("word") or "").strip().lower()
            if word in words and word not in rows:
                rows[word] = row
    return rows


def has_inflect_residue(zh: str) -> bool:
    """An inflection note is residue only when other gloss text surrounds it."""
    if not ZH_INFLECT.search(zh):
        return False
    rest = ZH_INFLECT.sub("", zh)
    rest = re.sub(r"[\s,，;；()（）]+", "", rest)
    return bool(rest)


def pos_mismatches(entries: list[list[str]], rows: dict[str, dict],
                   curated_en: set[str]) -> list[tuple[str, str, str, str]]:
    """Chosen Chinese gloss and English line belong to different POS families."""
    out = []
    for entry in entries:
        word = entry[0]
        row = rows.get(word)
        if not row or word in curated_en or word in build_dict.TRANSLATION_OVERRIDES:
            continue
        _zh, zh_family = build_dict.pick_translation(row.get("translation"))
        _en, en_family = build_dict.pick_definition(row.get("definition"), zh_family)
        if zh_family and en_family and zh_family != en_family:
            out.append((word, zh_family, en_family, entry[4][:30] if len(entry) > 4 else ""))
    return out


def classify(entries: list[list[str]]) -> dict[str, list[list[str]]]:
    cats: dict[str, list[list[str]]] = {
        "zh_domain": [], "en_marker": [], "zh_pos": [], "zh_inflect": [],
        "zh_no_cjk": [], "en_alt": [], "en_empty": [],
        "en_person": [], "en_place": [], "en_years": [], "zh_long": [],
    }
    for e in entries:
        en = e[3] if len(e) > 3 else ""
        zh = e[4] if len(e) > 4 else ""
        if zh.startswith("["):
            cats["zh_domain"].append(e)
        if EN_MARKER.match(en):
            cats["en_marker"].append(e)
        if ZH_POS.match(zh):
            cats["zh_pos"].append(e)
        if has_inflect_residue(zh):
            cats["zh_inflect"].append(e)
        if not CJK.search(zh):
            cats["zh_no_cjk"].append(e)
        if EN_ALT.match(en):
            cats["en_alt"].append(e)
        if not en.strip():
            cats["en_empty"].append(e)
        if EN_PERSON.search(en):
            cats["en_person"].append(e)
        if EN_PLACE.match(en):
            cats["en_place"].append(e)
        if EN_YEARS.search(en):
            cats["en_years"].append(e)
        if len(zh) > ZH_LONG:
            cats["zh_long"].append(e)
    return cats


DEFECT_KEYS = ["zh_domain", "en_marker", "zh_pos", "zh_inflect", "zh_no_cjk",
               "en_alt", "en_empty", "pos_mismatch"]
INFO_KEYS = ["en_person", "en_place", "en_years", "zh_long"]


def show(entries: list[list[str]], bank: set[str], limit: int = 6) -> str:
    out = []
    for e in entries[:limit]:
        tag = "*" if e[0] in bank else " "
        zh = e[4] if len(e) > 4 else ""
        en = e[3] if len(e) > 3 else ""
        out.append("    %s%-14s %-34s | %s" % (tag, e[0], zh[:34], en[:60]))
    return "\n".join(out)


def main() -> int:
    entries = load_entries()
    html = INDEX.read_text(encoding="utf-8")
    bank = set(build_dict.parse_lookup_words(html))
    cats = classify(entries)
    rows = load_rows({e[0] for e in entries})
    curated_en = set(build_dict.load_simple_definitions())
    mism = pos_mismatches(entries, rows, curated_en)

    lines = ["=== Built-in dictionary audit ==="]
    lines.append("entries: %d   bank lookup words: %d   frequent-only: %d" % (
        len(entries), len(bank), len(entries) - len(bank)))
    lines.append("")

    lines.append("-- defects (must be 0 in the bank) --")
    total_defect = 0
    for name in DEFECT_KEYS:
        if name == "pos_mismatch":
            items = mism
            b = sum(1 for m in mism if m[0] in bank)
            lines.append("[%s] %d (bank %d)" % (name, len(items), b))
            for word, tp, dp, zh in mism[:8]:
                lines.append("    %s%-14s zh[%s] vs en[%s]  %s" % (
                    "*" if word in bank else " ", word, tp, dp, zh))
            if not ECS.is_file():
                lines.append("    (skipped: cache/ecdict.csv missing)")
        else:
            items = cats[name]
            b = sum(1 for e in items if e[0] in bank)
            lines.append("[%s] %d (bank %d)" % (name, len(items), b))
            lines.append(show(items, bank))
        total_defect += b
    lines.append("bank defects: %d" % total_defect)
    lines.append("")

    lines.append("-- review / informational --")
    for name in INFO_KEYS:
        items = cats[name]
        b = sum(1 for e in items if e[0] in bank)
        lines.append("[%s] %d (bank %d)" % (name, len(items), b))
        lines.append(show(items, bank))
    lines.append("")

    report = "\n".join(lines)
    print(report)
    out = CACHE / "dict_audit_report.txt"
    out.write_text(report, encoding="utf-8")
    print("\n(report also written to %s)" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
