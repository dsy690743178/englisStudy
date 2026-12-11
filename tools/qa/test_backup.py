"""Progress backup, restore validation and certificate sharing text."""
from __future__ import annotations

import json

import pytest

from els_harness import APP_PATH


def saved_state(**overrides):
    state = {
        "currentAge": 13,
        "certName": "Lin",
        "graduated": False,
        "graduatedAt": 0,
        "theme": "dark",
        "lang": "en",
        "mistakes": {},
    }
    state.update(overrides)
    return state


def test_backup_round_trip_preserves_progress(app):
    state = saved_state(mistakes={
        "spell|apple": {
            "count": 2,
            "dueAt": 1234,
            "snap": {
                "type": "spell", "word": "", "zh": "苹果", "answer": "apple",
                "accept": [], "example": "", "exampleZh": "", "age": 6,
            },
        },
    })
    backup = app.make_backup(state)
    assert backup["format"] == "english-life-simulator"
    assert backup["version"] == 1
    assert backup["exportedAt"]
    assert backup["state"] == state
    assert app.parse_backup(json.dumps(backup)) == state


@pytest.mark.parametrize("text", ["", "not json", "null", "[]"])
def test_backup_parser_rejects_malformed_files(app, text):
    assert app.parse_backup(text) is None


@pytest.mark.parametrize("field,value", [
    ("format", "another-app"),
    ("version", 2),
])
def test_backup_parser_rejects_other_formats(app, field, value):
    backup = app.make_backup(saved_state())
    backup[field] = value
    assert app.parse_backup(json.dumps(backup)) is None


@pytest.mark.parametrize("field,value", [
    ("currentAge", 0),
    ("currentAge", 19),
    ("currentAge", 3.5),
    ("certName", 123),
    ("certName", "x" * 49),
    ("graduated", "true"),
    ("graduatedAt", "yesterday"),
    ("graduatedAt", -1),
    ("theme", "sepia"),
    ("lang", "fr"),
    ("mistakes", []),
])
def test_restore_rejects_invalid_state_fields(app, field, value):
    backup = app.make_backup(saved_state())
    backup["state"][field] = value
    assert app.parse_backup(json.dumps(backup)) is None


def test_restore_rejects_a_broken_mistake_entry(app):
    backup = app.make_backup(saved_state())
    backup["state"]["mistakes"] = {"spell|apple": {"count": "two"}}
    assert app.parse_backup(json.dumps(backup)) is None


def test_restore_accepts_a_legacy_count_only_mistake(app):
    backup = app.make_backup(saved_state())
    backup["state"]["mistakes"] = {"spell|apple": 3}
    restored = app.parse_backup(json.dumps(backup))
    assert restored["mistakes"]["spell|apple"]["count"] == 3
    assert restored["mistakes"]["spell|apple"]["snap"] is None


def test_graduation_repairs_the_age_and_keeps_the_date(app):
    restored = app.parse_backup(json.dumps(app.make_backup(saved_state(
        currentAge=4, graduated=True, graduatedAt=1764806400000,
    ))))
    assert restored["currentAge"] == 18
    assert restored["graduatedAt"] == 1764806400000


def test_a_non_graduated_save_cannot_keep_a_graduation_date(app):
    cleaned = app.clean_state(saved_state(graduatedAt=1764806400000))
    assert cleaned["graduatedAt"] == 0


def test_clean_state_still_repairs_hand_edited_local_saves(app):
    cleaned = app.clean_state({
        "currentAge": 99,
        "certName": "x" * 80,
        "graduated": "true",
        "theme": "sepia",
        "lang": "fr",
        "mistakes": {"spell|apple": {"count": 99}},
    })
    assert cleaned["currentAge"] == 1
    assert len(cleaned["certName"]) == 48
    assert cleaned["graduated"] is False
    assert cleaned["theme"] == "system"
    assert cleaned["lang"] == "bilingual"
    assert cleaned["mistakes"]["spell|apple"]["count"] == 5


def test_clean_state_keeps_prototype_named_keys_as_data(app):
    raw = json.loads('{"mistakes":{"__proto__":{"count":2}}}')
    cleaned = app.clean_state(raw)
    assert "__proto__" in cleaned["mistakes"]
    assert cleaned["mistakes"]["__proto__"]["count"] == 2


def test_certificate_text_contains_the_name_and_graduation(app):
    text = app.certificate_text(saved_state(
        currentAge=18, graduated=True, graduatedAt=1764806400000,
        certName="Lin Xia", lang="en",
    ))
    assert "Certificate of Graduation" in text
    assert "Lin Xia" in text
    assert "2025" in text
    assert "毕业证书" not in text


def test_bilingual_certificate_text_contains_both_languages(app):
    text = app.certificate_text(saved_state(
        currentAge=18, graduated=True, lang="bilingual", certName="Lin",
    ))
    assert "Certificate of Graduation" in text
    assert "毕业证书" in text
    assert text.count("Lin") == 2


def test_certificate_reset_is_only_available_from_the_menu():
    source = APP_PATH.read_text(encoding="utf-8")
    assert 'data-action="start-over"' not in source
    assert "function requestStartOver" not in source
    assert 'id="resetBtn"' in source


def test_boot_overlay_is_dismissed_after_the_first_render():
    source = APP_PATH.read_text(encoding="utf-8")
    assert 'class="is-booting"' in source
    assert 'id="bootOverlay"' in source
    boot = source.split("/* ================= Boot ================= */", 1)[1]
    assert boot.index("render();") < boot.index("window.requestAnimationFrame(finishBoot)")
