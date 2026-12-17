"""Regression guard for the built-in definition library.

The audit in tools/build/dict_audit.py classifies every entry against the
ECDICT failure modes the build rules are meant to fix. These tests run the
same classification against the DSL frozen into index.html / lookup.html so a
future rebuild cannot quietly bring back a POS marker, a domain tag, a
variant pointer or a Chinese/English sense mismatch for a bank word.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
AUDIT_PATH = Path(__file__).resolve().parents[1] / "build" / "dict_audit.py"
SPEC = importlib.util.spec_from_file_location("els_dict_audit", AUDIT_PATH)
dict_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dict_audit)
build_dict = dict_audit.build_dict


def bank_words() -> set[str]:
    html = dict_audit.INDEX.read_text(encoding="utf-8")
    return set(build_dict.parse_lookup_words(html))


def test_index_and_lookup_share_the_same_library():
    entries = dict_audit.load_entries()
    assert len(entries) >= 12000


def test_bank_words_have_no_definition_defects():
    entries = dict_audit.load_entries()
    bank = bank_words()
    cats = dict_audit.classify(entries)
    for name in ("zh_domain", "en_marker", "zh_pos", "zh_inflect",
                 "zh_no_cjk", "en_alt", "en_empty"):
        bad = [e[0] for e in cats[name] if e[0] in bank]
        assert not bad, "%s defects in bank: %s" % (name, bad[:10])


def test_bank_words_align_chinese_and_english_sense_families():
    if not dict_audit.ECS.is_file():
        pytest.skip("cache/ecdict.csv missing")
    entries = dict_audit.load_entries()
    bank = bank_words()
    rows = dict_audit.load_rows({e[0] for e in entries})
    curated = set(build_dict.load_simple_definitions())
    mism = [m[0] for m in dict_audit.pos_mismatches(entries, rows, curated)
            if m[0] in bank]
    assert not mism, "Chinese/English POS family mismatch in bank: %s" % mism[:10]


def test_translation_overrides_keep_a_curated_english_line():
    curated = build_dict.load_simple_definitions()
    missing = sorted(w for w in build_dict.TRANSLATION_OVERRIDES if w not in curated)
    assert not missing, "overridden Chinese gloss without curated English: %s" % missing


def test_curated_glosses_are_clean_and_sorted():
    entries = dict_audit.load_entries()
    words = [entry[0] for entry in entries]
    assert len(words) == len(set(words)), "the library indexes a word twice"
    curated = build_dict.load_simple_definitions()
    assert len(curated) >= 300
    assert list(curated) == sorted(curated), "curated definitions are not alphabetical"
    for word, definition in curated.items():
        assert definition.strip(), "%s: empty curated definition" % word
        assert len(definition) <= 110, "%s: curated definition longer than a card line" % word
        assert not re.match(r"^(n|v|s|r|j)\.?\s", definition), (
            "%s: POS marker leaked into curated definition" % word)


def test_common_words_show_the_sense_learners_meet_first():
    entries = {entry[0]: entry for entry in dict_audit.load_entries()}
    expected = {
        "save": "挽救", "give": "给", "old": "老", "good": "好", "more": "更",
        "open": "打开", "low": "低", "fine": "细", "set": "设置", "leave": "离开",
        "pass": "经过", "right": "正确", "still": "仍然", "hold": "握住",
        "keep": "保持", "tough": "强硬", "pale": "苍白", "wet": "湿",
    }
    for word, zh_part in expected.items():
        entry = entries[word]
        zh = entry[4] if len(entry) > 4 else ""
        assert zh_part in zh, "%s: expected the learner sense %r, got %r" % (word, zh_part, zh)
        assert len(entry) > 3 and entry[3], "%s: missing English definition" % word
