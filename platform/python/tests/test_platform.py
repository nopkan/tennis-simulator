from pathlib import Path

import pytest

from dropshot_platform.config import platform_config, repo_root
from dropshot_platform.events import ALL_EVENT_MODELS, MachineCommand, ShotHandoff
from dropshot_platform import i18n
from dropshot_platform.games import GameControllerAction, discover_games


def test_repo_root_and_platform_config():
    root = repo_root()
    assert (root / "config/platform.yaml").is_file()
    cfg = platform_config()
    assert {"gateway", "machine", "vision", "inference"} <= set(cfg.services)
    ports = [s.port for s in cfg.services.values()]
    assert len(ports) == len(set(ports)), "service ports must be unique"


def test_every_event_has_a_unique_event_name():
    names = [m.model_fields["event"].default for m in ALL_EVENT_MODELS]
    assert len(names) == len(set(names))


def test_shot_handoff_roundtrip():
    shot = ShotHandoff(
        shot_id="s1", track_id="t1", impact_monotonic_ns=1, calibration_id="c",
        screen_contact_m=(3.1, 0.0, 1.7), velocity_mps=(1.0, -30.0, 2.0),
        speed_kph=108.0, impact_kind="synthetic", confidence=0.9,
    )
    again = ShotHandoff.model_validate_json(shot.model_dump_json())
    assert again.shot_id == "s1" and again.event == "shot.handoff"


def test_machine_command_limits():
    with pytest.raises(ValueError):
        MachineCommand(action="aim", aim_lr=5000, aim_ud=1000)
    with pytest.raises(ValueError):
        MachineCommand(action="set_spin", spin=9)


def test_games_discovered_and_template_skipped():
    games = discover_games(include_disabled=True)
    assert "_template" not in games
    for game in games.values():
        assert game.folder is not None and Path(game.folder).name == game.id


def test_controller_actions_validated():
    assert GameControllerAction(id="reset", confirm=True).label_key == "reset"
    for bad in ("demo_shot", "Reset", "../x", ""):
        with pytest.raises(ValueError):
            GameControllerAction(id=bad)


def test_every_controller_action_has_a_label_in_every_language():
    for game in discover_games(include_disabled=True).values():
        for language in ("en", "th", "zh"):
            strings = i18n.catalog(language)
            for action in game.controller.actions:
                assert f"game.{game.id}.{action.label_key}" in strings, (game.id, action.id, language)
