"""The curated exam-word bank: recognition-only questions at stages 12-18.

These tests pin the content contract, not the exact word list: every exam entry
is a meaning question with four Chinese labels, the English word is the prompt,
the words never enter the typed bank, and a saved mistake still renders and
grades after the fact.
"""
from __future__ import annotations

import pytest

EXAM_AGES = list(range(12, 19))


def exam_levels(app):
    return app.call("examBank")["levels"]


def exam_entries(app):
    entries = []
    for level in exam_levels(app):
        entries.extend(level["entries"])
    return entries


def first_exam(app):
    return exam_entries(app)[0]


def test_the_exam_bank_has_900_unique_recognition_questions(app):
    reply = app.call("examBank")
    assert reply["total"] == 900
    assert [level["age"] for level in reply["levels"]] == EXAM_AGES
    words = set()
    labels = set()
    for level in reply["levels"]:
        assert level["count"] == len(level["entries"])
        for entry in level["entries"]:
            assert entry["type"] == "meaning"
            assert entry["origin"] == "exam"
            assert entry["age"] == level["age"]
            assert entry["word"] == entry["answer"]
            assert entry["word"] not in words, "duplicate exam word %r" % entry["word"]
            assert entry["zh"] not in labels, "duplicate Chinese label %r" % entry["zh"]
            options = entry["options"]
            assert len(options) == 4, "exam %r offers %s labels" % (entry["word"], len(options))
            assert len(set(options)) == 4, "exam %r repeats a label" % entry["word"]
            assert entry["zh"] in options, "exam %r lost its correct label" % entry["word"]
            assert entry["answer"] not in options, "exam %r leaked English into labels" % entry["word"]
            words.add(entry["word"])
            labels.add(entry["zh"])
    assert len(words) == 900


def test_exam_words_never_enter_the_typed_bank(app):
    typed = set()
    for age in range(1, 19):
        for entry in app.entries(age):
            typed.add(entry["answer"].strip().lower())
    collisions = sorted({entry["word"] for entry in exam_entries(app)} & typed)
    assert not collisions, "exam words became typed answers: %s" % ", ".join(collisions)


@pytest.mark.parametrize("age", EXAM_AGES)
def test_plain_study_keeps_typed_questions_and_adds_exam_words(app, age):
    pool = app.call("studyPool", age=age)["ok"]
    typed = [entry for entry in pool if entry["origin"] != "exam"]
    exam = [entry for entry in pool if entry["origin"] == "exam"]
    assert typed, "age %s lost its typed Study questions" % age
    assert exam, "age %s has no exam words in Study" % age
    assert all(entry["type"] in ("spell", "sentence") for entry in typed)
    assert all(entry["type"] == "meaning" and entry["word"] == entry["answer"] for entry in exam)
    assert all(len(entry["options"]) == 4 for entry in exam)


def test_study_can_answer_an_exam_question_by_its_label(app):
    exam = first_exam(app)
    seed = [{
        "type": "meaning",
        "origin": "exam",
        "age": exam["age"],
        "word": exam["word"],
        "zh": exam["zh"],
        "answer": exam["answer"],
        "accept": [],
        "options": exam["options"],
    }]
    view = app.study(age=exam["age"], seed=seed)
    question = view["question"]
    assert question["type"] == "meaning"
    assert question["origin"] == "exam"
    assert question["answer"] == exam["answer"]
    assert set(question["options"]) == set(exam["options"])
    assert view["card"].count('data-action="study-meaning"') == 4

    wrong = app.study_meaning("__not_a_label__")
    assert wrong["correct"] is False
    right = app.study_meaning(exam["zh"])
    assert right["correct"] is True


def test_a_saved_exam_mistake_keeps_its_snapshot(app):
    exam = first_exam(app)
    saved = app.record(exam, correct=False, age=exam["age"])
    assert saved["key"] == "meaning|" + exam["answer"]
    assert saved["snap"]["type"] == "meaning"
    assert saved["snap"]["origin"] == "exam"
    assert saved["snap"]["word"] == exam["word"]
    assert saved["snap"]["zh"] == exam["zh"]
    assert set(saved["snap"]["options"]) == set(exam["options"])

    clean = app.clean_entry({"count": 1, "snap": saved["snap"], "dueAt": 0})
    assert clean["snap"]["origin"] == "exam"
    rows = app.review_order({saved["key"]: clean}, age=exam["age"])
    assert rows and rows[0]["answer"] == exam["answer"]


def test_a_due_exam_mistake_reaches_the_challenge_and_grades_by_label(app):
    exam = first_exam(app)
    saved = app.record(exam, correct=False, age=exam["age"])
    mistakes = {saved["key"]: {"count": saved["count"], "snap": saved["snap"], "dueAt": 0}}
    paper = app.papers(exam["age"], count=1, mistakes=mistakes)[0]
    exam_questions = [question for question in paper if question["origin"] == "exam"]
    assert exam_questions, "the paper has no exam question"
    assert any(question["answer"] == exam["answer"] for question in exam_questions), (
        "the due exam mistake did not reach the paper")

    wrong = app.call("examQuizAnswer", age=exam["age"], pick="wrong",
                     mistakes=mistakes)["ok"]
    assert wrong["origin"] == "exam"
    assert wrong["score"] == 0
    assert wrong["answered"] is True
    assert wrong["card"].count('data-action="quiz-meaning"') == 4
    assert "word-xl" in wrong["card"]
    assert "prompt-en" not in wrong["card"]
    assert "is-text" not in wrong["card"]

    right = app.call("examQuizAnswer", age=exam["age"], pick="correct",
                     mistakes=mistakes)["ok"]
    assert right["origin"] == "exam"
    assert right["score"] == 1
    assert right["response"] == right["zh"]
