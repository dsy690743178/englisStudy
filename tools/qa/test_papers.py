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
    # Ages 1-5 stay picture questions; every text stage is asked for meaning in a paper.
    return "emoji" if age in EMOJI_AGES else "meaning"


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
def test_meaning_questions_in_a_paper_are_well_formed(app, age):
    for paper in app.papers(age, count=3):
        for question in paper:
            if question["type"] != "meaning":
                continue
            options = question["options"]
            assert len(options) == 4, "a meaning question offers %s options" % len(options)
            assert len(set(options)) == 4, "a meaning question repeats a label"
            assert question["hasAnswerInOptions"], (
                "the Chinese prompt %r is not among the options" % question["zh"])
            assert question["answer"] not in options, (
                "the English word leaked into the Chinese options: %r" % question["answer"])
            if question["origin"] == "exam":
                # Curated recognition words keep their English prompt and are
                # never reversed into a sentence-style label.
                assert question["word"] == question["answer"], (
                    "an exam question lost its English prompt: %r" % question["word"])
                assert question["srcAge"] >= 12, (
                    "an exam question came from age %s" % question["srcAge"])
            else:
                expected_origin = "spell" if 6 <= question["srcAge"] <= 12 else "sentence"
                assert question["origin"] == expected_origin, (
                    "a meaning question from age %s says origin %r" % (
                        question["srcAge"], question["origin"]))


@pytest.mark.parametrize("age", AGES)
def test_text_questions_in_a_paper_grade(app, age):
    for paper in app.papers(age, count=3):
        for question in paper:
            if question["type"] in ("emoji", "meaning"):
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


def test_every_text_stage_has_a_well_formed_meaning_pool(app):
    levels = app.call("meaningBank")["levels"]
    assert [level["age"] for level in levels] == list(range(6, 19))
    for level in levels:
        assert level["type"] == "meaning"
        assert level["count"] >= 100, (
            "age %s has only %s meaning questions" % (level["age"], level["count"]))
        assert level["origin"] == ("spell" if level["age"] <= 12 else "sentence")
        assert level["duplicates"] == 0, (
            "age %s repeats %s answers" % (level["age"], level["duplicates"]))
        assert not level["bad"], "age %s: %s" % (level["age"], level["bad"])


def test_study_still_asks_you_to_produce_the_english_for_the_original_bank(app):
    """A paper reverses the question; a seeded typed question stays typed."""
    typed = app.entries(13)[0]
    room = app.study(age=13, seed=[typed])
    assert room["question"]["type"] in ("spell", "sentence")


def js_esc(value):
    """The app's esc(): same order, and apostrophes become &#39; not &#x27;."""
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


@pytest.mark.parametrize("age", [6, 9, 12, 13, 18])
def test_the_challenge_card_renders_four_chinese_options(app, age):
    view = app.quiz(age, "meaning")
    question = view["question"]
    assert question["type"] == "meaning"
    assert view["card"].count('data-action="quiz-meaning"') == 4
    assert 'class="option-text"' in view["card"]
    for option in question["options"]:
        assert js_esc(option) in view["card"]
    assert js_esc(question["answer"]) in view["card"]


def test_the_challenge_card_still_renders_pictures_at_age_one(app):
    view = app.quiz(1, "emoji")
    assert view["question"]["type"] == "emoji"
    assert view["card"].count('data-action="quiz-emoji"') == 4


def test_a_challenge_meaning_pick_is_graded_by_the_label(app):
    assert app.quiz_answer(7, "wrong")["score"] == 0
    assert app.quiz_answer(7, "wrong")["answered"] is True
    right = app.quiz_answer(7, "correct")
    assert right["score"] == 1
    assert right["response"] == right["zh"]
    # The English word is the prompt, never an accepted answer.
    assert app.quiz_answer(7, "the-english-prompt-is-not-a-label")["score"] == 0


@pytest.mark.parametrize("age", [2, 5, 6, 12, 13, 17])
def test_a_perfect_paper_passes_and_the_result_recomputes_every_item(app, age):
    plan = app.plan(age)
    result = app.play_paper(age)
    assert result["total"] == plan["total"]
    assert result["score"] == plan["total"]
    assert result["passed"] is True
    assert result["allCorrect"] is True, "finishQuiz() recomputed an item as wrong"
    assert result["age"] == age + 1
    assert result["graduated"] is False
    assert "result-analysis" in result["card"]
    if age >= 6:
        assert "meaning" in result["types"]


def test_a_perfect_paper_at_the_last_stage_graduates(app):
    result = app.play_paper(18)
    assert result["passed"] is True
    assert result["graduated"] is True
    assert result["age"] == 18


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
    ("meaning", "apple", "香蕉", "unknown"),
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
