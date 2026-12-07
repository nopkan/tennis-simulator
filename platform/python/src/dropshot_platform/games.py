"""Game manifests (``games/<id>/game.yaml``) and discovery.

A game is a self-contained folder:

    games/<id>/
      game.yaml        manifest (this model), incl. the tablet buttons (``controller:``)
      service/         Python microservice with the game rules (own venv)
      unity/           Unity UPM package with the game's scene/scripts (all visuals)
      i18n/            en.json, th.json, zh.json (player text)
      art/             assets produced by Codex (models, textures, UI, audio)
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

from .config import platform_config, repo_root

GAME_ID_RE = re.compile(r"^[a-z][a-z0-9-]{1,39}$")


class GameServiceSpec(BaseModel):
    project: str = "service"
    module: str
    port: int


class GameUnitySpec(BaseModel):
    package: str
    entry_class: str | None = None


class GameMachineSpec(BaseModel):
    may_request_feeds: bool = False
    default_settings: dict[str, int] = Field(default_factory=dict)


ACTION_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
RESERVED_ACTIONS = {"demo_shot"}  # handled by the gateway itself


class GameControllerAction(BaseModel):
    """A button on the tablet while this game is active. The gateway forwards a press to the game
    service as ``POST /actions/<id>``. The label is the i18n key ``game.<game id>.<label>``."""

    id: str
    label: str | None = None   # defaults to the id
    confirm: bool = False      # ask "are you sure?" on the tablet first

    @field_validator("id")
    @classmethod
    def _valid_action(cls, value: str) -> str:
        if not ACTION_ID_RE.match(value) or value in RESERVED_ACTIONS:
            raise ValueError(f"action id must be snake_case and not one of {sorted(RESERVED_ACTIONS)}")
        return value

    @property
    def label_key(self) -> str:
        return self.label or self.id


class GameControllerSpec(BaseModel):
    """What the Android controller app shows for this game. The tablet is a controller only: all
    visuals and information are on the projector (Unity)."""

    machine_panel: bool = True   # PUSUN controls (mode, DIR, START/STOP, freq/speed/spin)
    demo_shot: bool = True       # "Demo shot" button while vision is synthetic (no cameras yet)
    actions: list[GameControllerAction] = Field(default_factory=list)


class GameManifest(BaseModel):
    id: str
    name: str
    version: str = "0.1.0"
    description: str = ""
    enabled: bool = True
    listed: bool = True     # shown on the player home screen (projector + tablet)
    order: int = 100        # position on the home screen, lowest first
    requires: list[str] = Field(default_factory=lambda: ["gateway", "vision"])
    service: GameServiceSpec
    unity: GameUnitySpec
    machine: GameMachineSpec = Field(default_factory=GameMachineSpec)
    controller: GameControllerSpec = Field(default_factory=GameControllerSpec)

    folder: Path | None = Field(default=None, exclude=True)

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        if not GAME_ID_RE.match(value):
            raise ValueError("game id must be kebab-case: lowercase letters, digits, '-'")
        return value

    @property
    def service_dir(self) -> Path:
        assert self.folder is not None
        return self.folder / self.service.project

    @property
    def art_dir(self) -> Path:
        """Unity Resources folder of this game (the tile is also served to the tablet app)."""
        assert self.folder is not None
        return self.folder / "unity/Runtime/Resources/Games" / self.id


def games_dir() -> Path:
    return repo_root() / platform_config().games.dir


def load_manifest(folder: Path) -> GameManifest:
    data = yaml.safe_load((folder / "game.yaml").read_text(encoding="utf-8"))
    manifest = GameManifest.model_validate(data)
    if manifest.id != folder.name:
        raise ValueError(f"{folder}: game.yaml id '{manifest.id}' must match folder name")
    manifest.folder = folder
    return manifest


def discover_games(include_disabled: bool = False) -> dict[str, GameManifest]:
    found: dict[str, GameManifest] = {}
    root = games_dir()
    if not root.is_dir():
        return found
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if not (folder / "game.yaml").is_file():
            continue
        manifest = load_manifest(folder)
        if manifest.enabled or include_disabled:
            found[manifest.id] = manifest
    ports: dict[int, str] = {}
    for manifest in found.values():
        other = ports.get(manifest.service.port)
        if other:
            raise ValueError(f"games '{other}' and '{manifest.id}' share port {manifest.service.port}")
        ports[manifest.service.port] = manifest.id
    return found
