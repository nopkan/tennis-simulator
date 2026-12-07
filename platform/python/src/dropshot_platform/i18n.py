"""UI text in every supported language (projector + tablet).

Catalogs are flat JSON objects ``{"key": "text"}``:

    platform/i18n/<lang>.json          platform text (home, pairing, machine panel, ...)
    games/<id>/i18n/<lang>.json        game text; served with the prefix ``game.<id>.``

``{name}`` placeholders are filled by the UI. English is the reference: every other language must
have exactly the same keys (``missing_keys`` is checked by the platform tests).
"""

from __future__ import annotations

import json
from pathlib import Path

from .config import platform_config, repo_root
from .games import discover_games

REFERENCE = "en"


def languages() -> list[str]:
    return list(platform_config().ui.languages)


def default_language() -> str:
    return platform_config().ui.default_language


def _read(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError(f"{path} must be a flat JSON object of strings")
    return data


def _sources() -> list[tuple[str, Path]]:
    """(key prefix, folder) for the platform and every game."""
    found = [("", repo_root() / "platform/i18n")]
    for manifest in discover_games(include_disabled=True).values():
        assert manifest.folder is not None
        found.append((f"game.{manifest.id}.", manifest.folder / "i18n"))
    return found


def catalog(language: str) -> dict[str, str]:
    """All strings for ``language``; keys missing in it fall back to English."""
    if language not in languages():
        raise KeyError(f"unsupported language {language!r}; supported: {languages()}")
    merged: dict[str, str] = {}
    for prefix, folder in _sources():
        strings = _read(folder / f"{REFERENCE}.json") | _read(folder / f"{language}.json")
        merged.update({prefix + key: value for key, value in strings.items()})
    return merged


def format_text(text: str, **values: object) -> str:
    """Fill ``{name}`` placeholders (same rule as Unity's Localization.T and the Android app)."""
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def missing_keys() -> dict[str, list[str]]:
    """``{"<folder>/<lang>.json": [keys missing or extra vs English]}`` - empty when complete."""
    problems: dict[str, list[str]] = {}
    root = repo_root()
    for _prefix, folder in _sources():
        reference = _read(folder / f"{REFERENCE}.json")
        if not reference:
            continue
        for language in languages():
            if language == REFERENCE:
                continue
            strings = _read(folder / f"{language}.json")
            diff = sorted(set(reference) ^ set(strings))
            if diff:
                problems[str((folder / f"{language}.json").relative_to(root))] = diff
    return problems
