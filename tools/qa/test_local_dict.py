"""Invariants of the built-in definition library.

The library is the first thing a lookup consults, so it must cover every word
the app would send online, and every entry must render as a definition card
without a network request.
"""
from __future__ import annotations

import re

import pytest

from els_harness import APP_PATH, App


AGES = range(1, 19)

KNOWN_TAGS = {"zk", "gk", "cet4", "cet6", "ky", "toefl", "ielts", "gre"}


def lookup_word(question) -> str:
    """definitionWord() in the app: the word a lookup would actually query."""
    raw = question["word"] if question["type"] == "emoji" else (
        question["answer"] if question["type"] == "spell" else "")
    word = str(raw or "").strip().lower()
    if not word or " " in word:
        return ""
    cleaned = re.sub(r"[^a-z'-]", "", word)
    return cleaned if cleaned == word else ""


@pytest.fixture(scope="module")
def lookup_words(app):
    words = {}
    for age in AGES:
        for question in app.entries(age):
            word = lookup_word(question)
            if word:
                words.setdefault(word, question["type"])
    return words


def test_the_library_is_lazy_but_first_lookup_is_offline():
    handle = App()
    try:
        assert handle.local_dict_ready() is False
        assert handle.local_entry("apple")["local"] is True
        assert handle.local_dict_ready() is True
    finally:
        handle.close()


def test_warming_waits_until_the_first_render():
    source = APP_PATH.read_text(encoding="utf-8")
    script = source.split("/* ================= Boot ================= */", 1)[0]
    assert script.count("parseLocalDict(LOCAL_DICT_DSL);") == 1
    ensure = script.split("function ensureLocalDict()", 1)[1].split("function scheduleLocalDict()", 1)[0]
    assert "parseLocalDict(LOCAL_DICT_DSL);" in ensure
    boot = source.split("/* ================= Boot ================= */", 1)[1]
    assert boot.index("render();") < boot.index("requestAnimationFrame(finishBoot)")
    assert "function finishBoot()" in boot
    finish = boot.split("function finishBoot()", 1)[1].split("state = loadState();", 1)[0]
    assert "scheduleLocalDict();" in finish
    assert "requestIdleCallback(warm, { timeout: 2000 })" in script
    assert "setTimeout(warm, 500)" in script


def test_the_library_covers_every_word_the_app_would_look_up(app, lookup_words):
    assert lookup_words, "the bank offers no lookup words at all"
    missing = sorted(word for word in lookup_words if not app.local_known(word))
    assert not missing, (
        "%d of %d lookup words have no built-in definition, e.g. %s" % (
            len(missing), len(lookup_words), ", ".join(missing[:10])))


def test_every_local_entry_renders_as_a_card(app, lookup_words):
    for word in sorted(lookup_words):
        entry = app.local_entry(word)
        assert entry is not None, "%s: the library knows the word but offers no entry" % word
        assert entry["word"] == word
        assert entry["meanings"], "%s: an entry without meanings cannot render" % word
        for meaning in entry["meanings"]:
            assert meaning["lines"], "%s: a meaning without lines cannot render" % word
            for line in meaning["lines"]:
                assert line["text"], "%s: an empty definition line" % word


def test_every_local_entry_carries_a_gloss(app, lookup_words):
    """A Chinese-speaking learner reads the card: Chinese or English must show."""
    for word in sorted(lookup_words):
        entry = app.local_entry(word)
        texts = [line["text"] for meaning in entry["meanings"] for line in meaning["lines"]]
        assert any(texts), "%s: an entry with no gloss at all" % word


def test_local_tags_are_from_the_known_set(app, lookup_words):
    for word in sorted(lookup_words):
        entry = app.local_entry(word)
        unknown = set(entry["tags"]) - KNOWN_TAGS
        assert not unknown, "%s: unknown exam tag(s) %s" % (word, sorted(unknown))


def test_local_phonetics_look_like_phonetics(app, lookup_words):
    for word in sorted(lookup_words):
        entry = app.local_entry(word)
        phonetic = entry["phonetic"]
        assert phonetic == "" or phonetic.startswith("/"), (
            "%s: phonetic %r is neither empty nor slashed" % (word, phonetic))


def test_the_expanded_library_is_large_and_chinese_first(app):
    words = app.local_dict_words()
    assert len(words) >= 12000, "the common-word library is smaller than its target"
    for word in words:
        entry = app.local_entry(word)
        assert entry is not None, "%s: indexed but not resolvable" % word
        first_line = entry["meanings"][0]["lines"][0]["text"]
        assert re.search(r"[\u4e00-\u9fff]", first_line), "%s: no Chinese-first gloss" % word


def test_a_local_hit_needs_no_network(app):
    """The sandbox has no fetch, so a resolved entry proves the library answered."""
    entry = app.lookup("apple")
    assert entry is not None, "the sandbox resolved no entry for apple"
    assert entry["local"], "apple was not answered by the built-in library"


def test_an_unknown_word_still_resolves_silently(app):
    """Not in the library and no network available: null, never an error."""
    assert app.lookup("qqzzxxww") is None
    assert app.lookup("") is None


def test_common_entries_have_simple_definitions_and_collocations(app):
    for word in ("apple", "book", "water", "learn", "home"):
        entry = app.local_entry(word)
        assert entry is not None
        assert entry["meanings"][0]["lines"][1]["lang"] == "en"
        assert len(entry["meanings"][0]["lines"][1]["text"]) <= 110
        assert entry["collocations"], "%s: no curated collocations" % word
        assert all(word in phrase.lower() for phrase in entry["collocations"])


def test_most_entries_have_an_example_and_many_have_chinese(app):
    words = app.local_dict_words()
    examples = [(word, app.local_entry(word)["example"]) for word in words
                if (app.local_entry(word) or {}).get("example")]
    assert len(examples) / len(words) >= 0.90
    with_chinese = [(word, example) for word, example in examples
                    if re.search(r"[\u4e00-\u9fff]", example["zh"])]
    assert len(with_chinese) / len(examples) >= 0.30
    for word, example in examples[:500]:
        assert example["en"], "%s: empty English example" % word


def test_definition_card_puts_chinese_first_and_marks_online_english(app):
    local = app.local_entry("apple")
    html = app.definition_html(local)
    assert html.index("definition-gloss") < html.index("definition-en")
    assert "definition-badge" not in html
    assert "apple pie" in html.replace('<mark class="definition-mark">apple</mark>', "apple")
    assert "definition-mark" in html
    assert "definition-example-zh" in html
    assert "definition-example-box" not in app.definition_html(local, hide_example=True)

    online = app.normalize_dict_entry([{
        "word": "onlineword",
        "meanings": [{"partOfSpeech": "noun", "definitions": [
            {"definition": "A plain English definition.", "example": "An onlineword appears."}
        ]}]
    }])
    assert online is not None
    html = app.definition_html(online)
    assert "仅英文释义" in html
    assert "A plain English definition." in html


def test_definition_card_escapes_dictionary_text(app):
    entry = app.local_entry("apple")
    entry["collocations"] = ["<img src=x onerror=alert(1)>"]
    entry["example"] = {"en": "<script>alert(1)</script>", "zh": "安全"}
    html = app.definition_html(entry)
    assert "<img src=x" not in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
