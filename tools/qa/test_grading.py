"""Property tests for the answer normalisation path.

The grading rules are the one place where a silent change breaks every learner
silently: a wrong answer that starts counting as right (or the other way round)
looks like "the app got easier", not like a bug. These tests pin the properties
the rules are supposed to have, on generated input rather than a fixed list.
"""
from __future__ import annotations

import re

from hypothesis import given, settings, strategies as st

SETTINGS = settings(max_examples=250, deadline=None)

ASCII_TEXT = st.text(
    alphabet=st.characters(min_codepoint=32, max_codepoint=126),
    min_size=0,
    max_size=40,
)
MIXED_TEXT = st.text(max_size=40)
WORDS = re.compile(r"[A-Za-z]+")
ARTICLES = {"a", "an", "the"}
PUNCT = re.compile(r"[.,!?;:\"]")
SPACE = re.compile(r"\s+")


@SETTINGS
@given(ASCII_TEXT)
def test_normalize_is_idempotent(app, text):
    once = app.normalize_one(text)
    assert app.normalize_one(once) == once


@SETTINGS
@given(MIXED_TEXT)
def test_normalize_is_idempotent_for_any_unicode(app, text):
    once = app.normalize_one(text)
    assert app.normalize_one(once) == once


@SETTINGS
@given(ASCII_TEXT)
def test_case_does_not_change_the_result(app, text):
    assert app.normalize_one(text) == app.normalize_one(text.lower())


@SETTINGS
@given(ASCII_TEXT)
def test_curly_apostrophe_is_the_same_as_straight(app, text):
    assert app.normalize_one(text) == app.normalize_one(text.replace("'", "\u2019"))


@SETTINGS
@given(ASCII_TEXT)
def test_meaningful_input_never_grades_as_empty(app, text):
    meaningful = [
        word for word in WORDS.findall(text.lower())
        if word not in ARTICLES
    ]
    if meaningful:
        assert app.normalize_one(text) != ""


@SETTINGS
@given(st.lists(st.sampled_from(["cat", "dog", "hello", "world", "run", "tree"]),
                min_size=1, max_size=5))
def test_case_punctuation_and_articles_do_not_split_a_counter(app, words):
    """Punctuation, case and article differences must not split one counter.

    An apostrophe is deliberately not part of the noise: it is what tells the
    normaliser that a contraction is a contraction.
    """
    base = " ".join(words)
    noisy = SPACE.sub(" ", PUNCT.sub(" ", base.upper()))
    keys = app.mistake_keys([
        {"type": "spell", "answer": base},
        {"type": "spell", "answer": noisy},
        {"type": "spell", "answer": "the " + noisy},
    ])
    assert len(set(keys)) == 1, keys


def test_contractions_expand_before_punctuation_is_stripped(app):
    cases = {
        "don't": "do not",
        "can't": "cannot",
        "won't": "will not",
        "shan't": "shall not",
        "it's": "it is",
        "I'm": "i am",
        "we're": "we are",
        "they'll": "they will",
        "he'd better": "he had better",
        "I'd rather": "i would rather",
        "she'd": "she would",
    }
    for raw, expected in cases.items():
        assert app.normalize_one(raw) == expected, raw


def test_articles_are_dropped_only_when_standalone(app):
    assert app.normalize_one("the cat") == "cat"
    assert app.normalize_one("a dog") == "dog"
    assert app.normalize_one("an apple") == "apple"
    assert app.normalize_one("cat the") == "cat"
    assert app.normalize_one("theatre") == "theatre"
    assert app.normalize_one("android") == "android"


def test_punctuation_and_spacing_are_insignificant(app):
    assert app.normalize_one("hello!") == "hello"
    assert app.normalize_one("hello.") == "hello"
    assert app.normalize_one("  hello   world  ") == "hello world"
    assert app.normalize_one("HeLLo, World!") == "hello world"


def test_empty_and_article_only_input_grades_as_empty(app):
    assert app.normalize_one("") == ""
    assert app.normalize_one("   ") == ""
    assert app.normalize_one("the a an") == ""
