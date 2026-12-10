"""Spaced review: when a missed question comes back.

A mistake carries the date it is next due. A wrong answer asks for a quick
return, a right answer pushes the encounter out, and a question scheduled for
later never takes a review slot in a Challenge.
"""
from __future__ import annotations

import time

import pytest

DAY_MS = 86400000
SLACK_MS = 5000


def now_ms() -> int:
    return int(time.time() * 1000)


def snap(answer: str, age: int = 6, zh: str = ""):
    """A minimal question snapshot - a text question needs nothing else."""
    return {"type": "spell", "word": "", "zh": zh, "answer": answer, "accept": [], "age": age}


def question(answer: str, zh: str = ""):
    return {"type": "spell", "word": "", "zh": zh, "answer": answer, "accept": []}


def seed(app, answer: str, count: int, due_at: int, age: int = 6):
    """One mistake under the key the app itself would write."""
    key = app.mistake_keys([{"type": "spell", "answer": answer}])[0]
    return {key: {"count": count, "snap": snap(answer, age), "dueAt": due_at}}


@pytest.mark.parametrize("start_count, correct, end_count, days", [
    (2, True, 1, 7),
    (3, True, 2, 4),
    (4, True, 3, 2),
    (5, True, 4, 1),
    (3, False, 4, 1),
    (5, False, 5, 1),
])
def test_the_wait_depends_on_what_the_count_becomes(app, start_count, correct, end_count, days):
    before = now_ms()
    entry = app.record(question("apple"), correct, mistakes=seed(app, "apple", start_count, 0))
    after = now_ms()
    assert entry["count"] == end_count
    assert before + days * DAY_MS - SLACK_MS <= entry["dueAt"] <= after + days * DAY_MS + SLACK_MS, (
        "count %s should wait %s days" % (end_count, days))


def test_the_last_right_answer_removes_the_mistake(app):
    assert app.record(question("apple"), True, mistakes=seed(app, "apple", 1, 0)) is None


def test_the_wait_only_ever_grows_as_the_count_falls(app):
    waits = []
    for start in (5, 4, 3, 2):
        entry = app.record(question("apple"), True, mistakes=seed(app, "apple", start, 0))
        waits.append(entry["dueAt"] - now_ms())
    assert waits == sorted(waits), "a question closer to mastery must wait longer: %s" % waits


def test_a_mistake_without_a_date_is_due_immediately(app):
    entry = app.clean_entry({"count": 3, "snap": snap("apple")})
    assert entry["count"] == 3
    assert entry["dueAt"] == 0
    picks = app.due_picks(mistakes=seed(app, "apple", 3, 0), limit=4)
    assert [pick["answer"] for pick in picks] == ["apple"]


def test_the_legacy_bare_count_still_reads(app):
    entry = app.clean_entry(3)
    assert entry["count"] == 3
    assert entry["dueAt"] == 0
    assert entry["snap"] is None


def test_a_broken_date_never_drops_the_mistake(app):
    entry = app.clean_entry({"count": 3, "snap": snap("apple"), "dueAt": "soon"})
    assert entry["count"] == 3
    assert entry["snap"]["answer"] == "apple"
    assert entry["dueAt"] == 0
    assert app.clean_entry({"count": 3, "snap": snap("apple"), "dueAt": -5})["dueAt"] == 0


def test_a_far_future_date_is_clamped_to_the_longest_wait(app):
    before = now_ms()
    entry = app.clean_entry({"count": 3, "snap": snap("apple"), "dueAt": 1e15})
    after = now_ms()
    assert before + 7 * DAY_MS - SLACK_MS <= entry["dueAt"] <= after + 7 * DAY_MS + SLACK_MS


def test_a_question_scheduled_for_later_stays_out_of_the_review_slots(app):
    later = now_ms() + 10 * DAY_MS
    picks = app.due_picks(mistakes=seed(app, "not-in-the-bank", 3, later), limit=4)
    assert picks == []


def test_a_due_question_reaches_the_review_slots(app):
    # The session is at age 8 and the question belongs to age 6: due is what counts.
    picks = app.due_picks(mistakes=seed(app, "not-in-the-bank", 3, 0, age=6), age=8, limit=4)
    assert [pick["answer"] for pick in picks] == ["not-in-the-bank"]


def test_a_heavier_count_does_not_jump_the_queue(app):
    now = now_ms()
    mistakes = {}
    mistakes.update(seed(app, "heavy", 5, now - 60 * 60 * 1000))
    mistakes.update(seed(app, "waiting", 1, now - 5 * DAY_MS))
    order = app.review_order(mistakes=mistakes)
    assert [entry["answer"] for entry in order] == ["waiting", "heavy"], (
        "the longest wait goes first, whatever the count")


def test_the_review_list_orders_the_longest_wait_first(app):
    now = now_ms()
    mistakes = {}
    mistakes.update(seed(app, "first", 1, now - 5 * DAY_MS))
    mistakes.update(seed(app, "second", 5, now - 1 * DAY_MS))
    mistakes.update(seed(app, "third", 3, now + 2 * DAY_MS))
    order = app.review_order(mistakes=mistakes)
    assert [entry["answer"] for entry in order] == ["first", "second", "third"]
    assert [entry["due"] for entry in order] == [True, True, False]


def test_a_paper_still_holds_its_planned_length_with_scheduled_mistakes(app):
    plan = app.plan(8)
    mistakes = seed(app, "not-in-the-bank", 3, now_ms() + 10 * DAY_MS)
    for paper in app.papers(8, count=3, mistakes=mistakes):
        assert len(paper) == plan["total"], "a paper must not shrink when a question is not due"
        assert all(question["answer"] != "not-in-the-bank" for question in paper)
