"""The example sentence that comes with a spelling question.

A word is easier to remember when it is seen in a sentence, so a spelling
question carries one. Two things must hold: the sentence has to use the answer,
and it must not show up before the learner has answered - it holds the answer,
so showing it early would give the question away.
"""
from __future__ import annotations

import re

SPELL_AGES = range(6, 13)


def test_most_spelling_questions_carry_an_example(app):
    """The bank is built offline, so a missing example is a gap worth seeing."""
    total = 0
    with_example = 0
    for age in SPELL_AGES:
        for entry in app.entries(age):
            total += 1
            if entry["example"]:
                with_example += 1
    assert with_example >= total * 0.9, (
        "only %s of %s spelling questions carry an example" % (with_example, total))


def test_an_example_uses_its_answer(app):
    """A sentence that does not contain the answer teaches nothing."""
    for age in SPELL_AGES:
        for entry in app.entries(age):
            example = entry["example"]
            if not example:
                continue
            assert entry["answer"].lower() in example.lower(), (
                "age %s: %r does not appear in %r" % (age, entry["answer"], example))


def test_an_example_reads_like_a_sentence(app):
    for age in SPELL_AGES:
        for entry in app.entries(age):
            example = entry["example"]
            if not example:
                continue
            assert example[0].isupper(), (
                "age %s: %r does not start with a capital" % (age, example))
            assert example[-1] in ".!?", (
                "age %s: %r does not end with a stop" % (age, example))
            assert 3 <= len(example.split()) <= 14, (
                "age %s: %r is not a short sentence" % (age, example))


def test_an_example_carries_no_dsl_separator(app):
    """A separator inside the sentence would split the question in two."""
    for age in SPELL_AGES:
        for entry in app.entries(age):
            for field in ("example", "exampleZh"):
                value = entry.get(field) or ""
                assert not re.search(r"[|~;]", value), (
                    "age %s: %r carries a DSL separator" % (age, value))


def test_the_answer_is_marked_inside_the_example(app):
    html = app.example_html("hat", "The boy has a hat.", "男孩有一顶帽子。")
    assert "The boy has a " in html
    assert '<b class="ex-answer">hat</b>' in html
    assert "男孩有一顶帽子。" in html


def test_an_example_without_an_answer_is_still_escaped(app):
    html = app.example_html("hat", "A <b>bold</b> claim & more.")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html


def test_a_question_without_an_example_shows_nothing(app):
    assert app.example_html("hat", "") == ""


def test_the_example_is_hidden_until_the_learner_answers(app):
    """The sentence holds the answer, so the screen must not show it first."""
    room = app.study(age=6)
    question = room["question"]
    if not question["example"]:
        return
    assert question["example"] not in room["card"], (
        "the example sentence is on the screen before the question is answered")
    assert question["example"] not in room["answerArea"]


def test_the_example_appears_after_the_learner_answers(app):
    room = app.study(age=6)
    question = room["question"]
    if not question["example"]:
        return
    after = app.study_answer(question["answer"])
    plain = re.sub(r"<[^>]+>", "", after["answerArea"]).replace("&#39;", "'")
    assert question["example"] in plain, (
        "the example sentence is missing after the answer")
    assert '<b class="ex-answer">' in after["answerArea"], (
        "the answer is not marked inside the example sentence")
