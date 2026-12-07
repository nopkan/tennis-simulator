import re

import pytest

from dropshot_platform import i18n

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def test_default_language_is_english():
    assert i18n.default_language() == "en"
    assert i18n.languages() == ["en", "th", "zh"]


def test_every_language_has_every_key():
    assert i18n.missing_keys() == {}


@pytest.mark.parametrize("language", ["th", "zh"])
def test_placeholders_match_english(language):
    en, other = i18n.catalog("en"), i18n.catalog(language)
    for key, text in en.items():
        assert set(PLACEHOLDER.findall(other[key])) == set(PLACEHOLDER.findall(text)), key


@pytest.mark.parametrize("language", ["th", "zh"])
def test_translations_are_not_english_copies(language):
    en, other = i18n.catalog("en"), i18n.catalog(language)
    same_allowed = {"app.name", "lang.en", "lang.th", "lang.zh", "common.kmh", "machine.dir", "pair.pin"}
    copied = [k for k, v in en.items() if other[k] == v and k not in same_allowed and not k.endswith(".unit")]
    assert copied == []


def test_game_strings_are_prefixed():
    strings = i18n.catalog("en")
    assert strings["game.practice.name"] == "Practice Mode"
    assert not any(key.startswith("game.sandbox.") for key in strings)  # sandbox has no player text


def test_unknown_language():
    with pytest.raises(KeyError):
        i18n.catalog("fr")
