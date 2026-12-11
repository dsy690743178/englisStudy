"""Invariants of the generated Challenge papers and their result analysis.

A paper is drawn at random, so the properties that matter are structural:
the right length, no question twice, nothing from a stage the learner has not
reached yet, and a picture question that still points at the right picture.
The result analysis is derived only from the finished paper and must never
change the questions, grading or save.
"""
from __future__ import annotations

import pytest

AGES = range(1, 19)
EMOJI_AGES = range(1, 6)
TEXT_AGES = range(6, 13)
SENTENCE_AGES = range(13, 19)


def band_of(age):
    if age in EMOJI_AGES:
        return "emoji"
    if age in TEXT_AGES:
        return "spell"
    return "sentence"


@pytest.mark.parametrize("age", AGES)
def test_a_paper_has_the_planned_length(app, age):
    plan = app.plan(age)
    paper = app.papers(age, count=1)[0]
    assert len(paper) == plan["total"], (
        "age %s: paper has %s questions, plan says %s" % (age, len(paper), plan["total"]))


@pytest.mark.parametrize("age", AGES)
def test_a_paper_never_repeats_a_question(app, age):
    for paper in app.papers(age, count=5):
        keys = [question["key"] for question in paper]
        assert len(set(keys)) == len(keys), "age %s: a question appears twice" % age


@pytest.mark.parametrize("age", AGES)
def test_a_paper_only_uses_stages_the_learner_has_reached(app, age):
    for paper in app.papers(age, count=5):
        for question in paper:
            assert question["srcAge"] is not None, (
                "age %s: %r is not in the bank" % (age, question["key"]))
            assert question["srcAge"] <= age, (
                "age %s pulls a question from age %s" % (age, question["srcAge"]))


@pytest.mark.parametrize("age", AGES)
def test_a_paper_carries_the_planned_number_of_current_stage_questions(app, age):
    plan = app.plan(age)
    # Age 1 has no stage below it, so it fills the whole paper from its own pool.
    expected = plan["total"] if age == 1 else plan["current"]
    for paper in app.papers(age, count=5):
        current = [q for q in paper if q["srcAge"] == age]
        assert len(current) == expected, (
            "age %s: paper holds %s questions from its own stage, expected %s" % (
                age, len(current), expected))


@pytest.mark.parametrize("age", AGES)
def test_the_question_type_matches_the_stage_it_came_from(app, age):
    for paper in app.papers(age, count=5):
        for question in paper:
            assert question["type"] == band_of(question["srcAge"]), (
                "age %s: a %s question came from age %s" % (
                    age, question["type"], question["srcAge"]))


@pytest.mark.parametrize("age", AGES)
def test_picture_questions_in_a_paper_stay_intact(app, age):
    for paper in app.papers(age, count=5):
        for question in paper:
            if question["type"] != "emoji":
                continue
            options = question["options"]
            option_words = question["optionWords"]
            assert len(options) == 4, "a picture question offers %s options" % len(options)
            assert len(option_words) == 4, (
                "a picture question carries %s option words" % len(option_words))
            assert question["hasAnswerInOptions"], (
                "the answer %r is not among the pictures" % question["answer"])
            assert len(set(options)) == 4, "a picture question repeats a picture"
            answer_at = options.index(question["answer"])
            assert option_words[answer_at] == question["word"], (
                "the picture of %r is paired with %r" % (
                    question["word"], option_words[answer_at]))


@pytest.mark.parametrize("age", AGES)
def test_text_questions_in_a_paper_grade(app, age):
    for paper in app.papers(age, count=3):
        for question in paper:
            if question["type"] == "emoji":
                continue
            assert app.grade([{
                "input": question["answer"],
                "answer": question["answer"],
                "accept": question["accept"],
            }])[0], "the answer %r of a paper question does not grade" % question["answer"]
            for variant in question["accept"]:
                assert app.grade([{
                    "input": variant,
                    "answer": question["answer"],
                    "accept": question["accept"],
                }])[0], "the accepted variant %r of a paper question does not grade" % variant


def test_building_a_paper_does_not_mutate_the_bank(app):
    before = {age: app.entries(age) for age in EMOJI_AGES}
    for age in AGES:
        app.papers(age, count=3)
    for age in EMOJI_AGES:
        after = app.entries(age)
        assert after == before[age], "drawing a paper changed the bank at age %s" % age


def result_item(question_type, answer, given, correct=False):
    return {
        "question": {"type": question_type, "answer": answer},
        "given": given,
        "correct": correct,
    }


@pytest.mark.parametrize("question_type,answer,given,expected", [
    ("spell", "apple", "", "blank"),
    ("spell", "apple", "appl", "spelling"),
    ("spell", "from", "form", "nearWord"),
    ("spell", "apple", "apple pie", "extra"),
    ("spell", "apple pie", "apple", "missing"),
    ("spell", "apple pie", "apple pie today", "extra"),
    ("spell", "apple pie", "pie apple", "wordOrder"),
    ("spell", "last year", "zzzz", "unknown"),
    ("spell", "last year", "last yeaz", "spelling"),
    ("spell", "apple", "banana", "unknown"),
    ("sentence", "I like apple pie", "I apple pie", "missing"),
    ("sentence", "I like apple pie", "I like apple pie today", "extra"),
    ("sentence", "I like apple pie", "I apple today", "mixed"),
    ("emoji", "🍎", "🍌", "picture"),
])
def test_result_errors_are_classified_without_grading_changes(app, question_type, answer, given, expected):
    assert app.classify_result_item(result_item(question_type, answer, given)) == expected


def test_result_analysis_counts_types_and_error_groups(app):
    items = [
        result_item("emoji", "🍎", "🍎", True),
        result_item("emoji", "🍎", "🍌"),
        result_item("spell", "apple", "apple", True),
        result_item("spell", "apple", "appl"),
        result_item("sentence", "I like apple pie", "I like apple pie", True),
        result_item("sentence", "I like apple pie", "I apple pie"),
    ]
    summary = app.summarize_result_items(items)
    assert summary["types"] == {
        "emoji": {"total": 2, "correct": 1},
        "spell": {"total": 2, "correct": 1},
        "sentence": {"total": 2, "correct": 1},
    }
    assert summary["errors"] == {"picture": 1, "spelling": 1, "missing": 1}
    assert summary["wrongCount"] == 3
    assert summary["nearCount"] == 2
    assert summary["unfamiliarCount"] == 1


def test_result_diff_marks_extra_and_missing_words_and_escapes_text(app):
    given = app.answer_diff_html("apple pie today", "apple pie", "given")
    assert 'class="diff-extra"' in given
    assert "today" in given
    correct = app.answer_diff_html("apple", "apple pie", "correct")
    assert 'class="diff-missing"' in correct
    assert "pie" in correct
    hostile = app.answer_diff_html("<script>alert(1)</script>", "safe", "given")
    assert "<script>" not in hostile
    assert "&lt;script&gt;" in hostile
