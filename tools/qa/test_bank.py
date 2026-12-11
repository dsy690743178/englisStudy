"""Invariants of the word bank itself.

The bank is hand-written DSL, so the failure mode is a typo: a duplicated
prompt, an answer that grades as empty, a variant that no longer counts as
correct, a picture question that lost one of its four options.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

BUILD_BANK_PATH = Path(__file__).resolve().parents[1] / "build" / "build_bank.py"
SPEC = importlib.util.spec_from_file_location("els_build_bank", BUILD_BANK_PATH)
build_bank = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_bank)

BUILD_PICTURES_PATH = Path(__file__).resolve().parents[1] / "build" / "build_pictures.py"
SPEC = importlib.util.spec_from_file_location("els_build_pictures", BUILD_PICTURES_PATH)
build_pictures = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_pictures)

EMOJI_AGES = range(1, 6)
TEXT_AGES = range(6, 13)
SENTENCE_AGES = range(13, 19)


def test_every_level_is_populated(app):
    levels = app.bank()["levels"]
    assert levels, "the bank has no levels"
    for level in levels:
        assert level["count"] > 0, "age %s is empty" % level["age"]


def test_every_level_holds_at_least_ten_questions(app):
    for level in app.bank()["levels"]:
        assert level["count"] >= 10, "age %s only has %s questions" % (
            level["age"], level["count"])


def test_the_index_covers_the_whole_bank(app):
    """Two entries that share a mistake key would collapse into one index slot.

    The indexer refuses the second entry, so a collision shows up here as a
    smaller index than bank - and the question becomes unreachable by lookup.
    """
    bank = app.bank()
    total = sum(level["count"] for level in bank["levels"])
    assert bank["indexed"] == total, (
        "bank holds %s questions but the index holds %s - two entries share a mistake key"
        % (total, bank["indexed"]))


def test_no_level_repeats_a_prompt(app):
    for level in app.bank()["levels"]:
        assert not level["duplicatePrompts"], "age %s repeats %s" % (
            level["age"], level["duplicatePrompts"])


def test_the_level_types_match_the_age_bands(app):
    expected = {}
    for age in EMOJI_AGES:
        expected[age] = "emoji"
    for age in TEXT_AGES:
        expected[age] = "spell"
    for age in SENTENCE_AGES:
        expected[age] = "sentence"
    for level in app.bank()["levels"]:
        assert level["type"] == expected[level["age"]], (
            "age %s holds %s questions" % (level["age"], level["type"]))


def test_text_stages_keep_the_expanded_pool(app):
    levels = {level["age"]: level["count"] for level in app.bank()["levels"]}
    for age in TEXT_AGES:
        assert levels[age] >= 300, "age %s has only %s spelling questions" % (age, levels[age])
    for age in SENTENCE_AGES:
        assert levels[age] >= 140, "age %s has only %s sentence questions" % (age, levels[age])


def test_sentence_lengths_increase_with_age(app):
    averages = []
    for age in SENTENCE_AGES:
        entries = app.entries(age)
        averages.append(sum(len(entry["answer"].split()) for entry in entries) / len(entries))
    assert all(lower < higher for lower, higher in zip(averages, averages[1:])), (
        "sentence difficulty no longer rises with age: %s" % averages)


def test_text_answers_are_meaningful(app):
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            assert entry["zh"], "age %s has an entry without a prompt" % age
            assert app.normalize_one(entry["answer"]), (
                "age %s: %r grades as an empty answer" % (age, entry["answer"]))


def test_every_accepted_variant_really_counts(app):
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            for variant in entry["accept"]:
                assert app.grade([{
                    "input": variant,
                    "answer": entry["answer"],
                    "accept": entry["accept"],
                }])[0], "age %s: %r is listed as accepted but does not grade" % (
                    age, variant)


def test_the_answer_itself_always_grades(app):
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            assert app.grade([{
                "input": entry["answer"],
                "answer": entry["answer"],
                "accept": entry["accept"],
            }])[0], "age %s: %r does not grade as its own answer" % (age, entry["answer"])


def test_a_wrong_answer_does_not_grade(app):
    """The other half of the contract: the app must be able to say no."""
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            assert not app.grade([{
                "input": entry["answer"] + " wrong",
                "answer": entry["answer"],
                "accept": entry["accept"],
            }])[0], "age %s: %r plus a wrong word grades as correct" % (
                age, entry["answer"])


def test_the_answer_grades_whatever_the_case(app):
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            assert app.grade([{
                "input": entry["answer"].upper(),
                "answer": entry["answer"],
                "accept": entry["accept"],
            }])[0], "age %s: %r only grades in one case" % (age, entry["answer"])


def test_picture_questions_keep_four_options(app):
    for age in EMOJI_AGES:
        for entry in app.entries(age):
            assert len(entry["options"]) == 4, "age %s: %r has %s options" % (
                age, entry["word"], len(entry["options"]))
            assert len(entry["optionWords"]) == 4, "age %s: %r has %s option words" % (
                age, entry["word"], len(entry["optionWords"]))
            assert entry["hasAnswerInOptions"], "age %s: %r is missing its own picture" % (
                age, entry["word"])


def test_picture_options_and_words_stay_in_step(app):
    """options[i] and optionWords[i] must describe the same picture.

    The picture lookup is by word, so a swapped pair would point every picture
    at the wrong word while the glyph stayed correct.
    """
    for age in EMOJI_AGES:
        for entry in app.entries(age):
            answer_at = entry["options"].index(entry["answer"])
            assert entry["optionWords"][answer_at] == entry["word"], (
                "age %s: the picture of %r is paired with %r" % (
                    age, entry["word"], entry["optionWords"][answer_at]))
            assert len(set(entry["optionWords"])) == 4, (
                "age %s: %r offers a word twice" % (age, entry["word"]))


def test_picture_glyphs_are_unique_per_level(app):
    for age in EMOJI_AGES:
        answers = [entry["answer"] for entry in app.entries(age)]
        assert len(set(answers)) == len(answers), "age %s repeats a glyph" % age


def test_no_entry_carries_dsl_separators(app):
    """A stray separator would silently split one question into two."""
    for age in range(1, 19):
        for entry in app.entries(age):
            for field in ("word", "zh", "answer"):
                value = entry.get(field) or ""
                assert "|" not in value and "~" not in value and ";" not in value, (
                    "age %s: %r carries a DSL separator" % (age, value))
            for variant in entry["accept"]:
                assert "|" not in variant and "~" not in variant and ";" not in variant, (
                    "age %s: %r carries a DSL separator" % (age, variant))


def test_no_accepted_variant_is_a_copy_of_the_answer(app):
    """A variant that repeats the answer verbatim is dead weight.

    A variant that only normalises to the same value is fine - "You're welcome"
    and "You are welcome" are different spellings of one answer.
    """
    for age in list(TEXT_AGES) + list(SENTENCE_AGES):
        for entry in app.entries(age):
            for variant in entry["accept"]:
                assert variant.strip().lower() != entry["answer"].strip().lower(), (
                    "age %s: %r is listed twice" % (age, variant))


def test_picture_words_are_unique_across_the_bank(app):
    """Two levels that share a word would offer the same picture twice."""
    seen = {}
    for age in EMOJI_AGES:
        for entry in app.entries(age):
            assert entry["word"] not in seen, "%r appears at ages %s and %s" % (
                entry["word"], seen.get(entry["word"]), age)
            seen[entry["word"]] = age


def test_picture_stages_keep_fifty_questions(app):
    levels = {level["age"]: level["count"] for level in app.bank()["levels"]}
    for age in EMOJI_AGES:
        assert levels[age] == 50, "age %s has %s picture questions" % (age, levels[age])


def test_every_picture_word_has_a_unique_fluent_icon(app):
    icons = {}
    for age in EMOJI_AGES:
        for entry in app.entries(age):
            icon = app.thumb_name(entry["word"])
            assert re.fullmatch(r"[a-z0-9-]+", icon), "%r has invalid icon %r" % (
                entry["word"], icon)
            assert icon not in icons, "%r and %r share icon %r" % (
                icons.get(icon), entry["word"], icon)
            icons[icon] = entry["word"]


def test_picture_source_matches_the_runtime_bank(app):
    source = build_pictures.read_entries()
    for age in EMOJI_AGES:
        expected = [entry for entry in source if entry["age"] == age]
        actual = app.entries(age)
        assert len(actual) == len(expected)
        for source_entry, runtime_entry in zip(expected, actual):
            codes = " ".join("%X" % ord(char) for char in runtime_entry["answer"])
            assert runtime_entry["word"] == source_entry["word"]
            assert codes == source_entry["codes"]
            assert app.thumb_name(runtime_entry["word"]) == source_entry["icon"]


def test_picture_build_is_idempotent():
    html = build_pictures.INDEX.read_bytes().decode("utf-8")
    assert "var THUMB_DSL" not in html
    assert build_pictures.inject(html, build_pictures.read_entries()) == html


def test_sentence_prompts_are_unique_across_levels(app):
    seen = {}
    for age in SENTENCE_AGES:
        for entry in app.entries(age):
            assert entry["zh"] not in seen, "%r appears at ages %s and %s" % (
                entry["zh"], seen.get(entry["zh"]), age)
            seen[entry["zh"]] = age


def test_sentence_variants_do_not_collide_with_other_questions(app):
    answer_owners = {}
    variant_owners = {}
    for age in SENTENCE_AGES:
        for entry in app.entries(age):
            owner = (age, entry["zh"])
            answer_owners[app.normalize_one(entry["answer"])] = owner
    for age in SENTENCE_AGES:
        for entry in app.entries(age):
            owner = (age, entry["zh"])
            for variant in entry["accept"]:
                key = app.normalize_one(variant)
                assert answer_owners.get(key, owner) == owner, (
                    "age %s: %r is already another question's answer" % (age, variant))
                assert variant_owners.get(key, owner) == owner, (
                    "age %s: %r is already accepted for another prompt" % (age, variant))
                variant_owners[key] = owner


def test_sentence_stages_keep_multiple_translations(app):
    for age in SENTENCE_AGES:
        entries = app.entries(age)
        with_variants = sum(bool(entry["accept"]) for entry in entries)
        assert with_variants >= 30, "age %s has only %s multi-translation questions" % (
            age, with_variants)


def test_curated_sentence_anchors_are_preserved(app):
    curated = build_bank.read_curated("sentences")
    assert {stage: len(entries) for stage, entries in curated.items()} == {
        stage: 30 for stage in SENTENCE_AGES
    }
    for stage, entries in curated.items():
        shipped = {entry["zh"]: entry for entry in app.entries(stage)}
        for zh, answer, accepts in entries:
            assert zh in shipped, "age %s lost curated prompt %r" % (stage, zh)
            assert shipped[zh]["answer"] == answer, "age %s changed curated answer %r" % (
                stage, zh)
            assert set(accepts) <= set(shipped[zh]["accept"]), (
                "age %s lost curated variants for %r" % (stage, zh))


def test_sentence_quality_rules_reject_known_bad_patterns():
    bad_cases = [
        ("他们所有的人都没有出席", "All of them are not present.", []),
        ("你看到什么拿什么", "What you see is what you get.", []),
        ("你得等一等看", "You will have to wait and see.",
         ["We'll have to wait and see."]),
        ("我不知道该怎么办", "I have no idea of what to do.", []),
        ("她赶上了巴士", "She was in time for the bus.", []),
        ("我们要采取措施，以免同样问题再次发生",
         "We should take measures to prevent the same problem from happening again.",
         ["We should take action so that the same problem does not happen again"]),
    ]
    for zh, answer, accepts in bad_cases[:-1]:
        assert build_bank.sentence_quality_issues(zh, answer, accepts), (
            "bad sentence was not rejected: %s" % zh)
    assert not build_bank.sentence_quality_issues(*bad_cases[-1])


def test_sentence_variant_check_keeps_paraphrases_and_rejects_changes():
    assert build_bank.variants_agree(
        "I look forward to hearing from you.", "I am looking forward to hearing from you.")
    assert not build_bank.variants_agree(
        "You will have to wait and see.", "We'll have to wait and see.")
    assert not build_bank.variants_agree(
        "What you see is what you get.", "Take whatever you see.")
