"""Repository root discovery and YAML configuration loading."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

ROOT_MARKER = "config/platform.yaml"


def repo_root() -> Path:
    """Return the repository root.

    ``DROPSHOT_ROOT`` wins (the supervisor sets it for every child process);
    otherwise walk up from this file and from the CWD looking for ``config/platform.yaml``.
    """
    env = os.environ.get("DROPSHOT_ROOT")
    if env:
        return Path(env).resolve()
    for start in (Path.cwd(), Path(__file__).resolve()):
        for candidate in (start, *start.parents):
            if (candidate / ROOT_MARKER).is_file():
                return candidate
    raise RuntimeError(
        f"Cannot locate the repository root (no {ROOT_MARKER} found). Set DROPSHOT_ROOT."
    )


def load_yaml(relative_or_absolute: str | Path) -> dict[str, Any]:
    path = Path(relative_or_absolute)
    if not path.is_absolute():
        path = repo_root() / path
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping at the top level")
    return data


def load_site_config(name: str) -> tuple[dict[str, Any], bool]:
    """Load ``config/<name>.yaml`` (site-specific, gitignored) or fall back to
    ``config/<name>.example.yaml``. Returns (data, is_example) so callers can refuse
    example geometry in live camera mode."""
    root = repo_root() / "config"
    site = root / f"{name}.yaml"
    if site.is_file():
        return load_yaml(site), False
    return load_yaml(root / f"{name}.example.yaml"), True


class BusServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 4222
    http_port: int = 8222
    executable: str = "nats-server"


class BusConfig(BaseModel):
    url: str = "nats://127.0.0.1:4222"
    server: BusServerConfig = Field(default_factory=BusServerConfig)


class ServiceSpec(BaseModel):
    project: str
    module: str
    port: int
    autostart: bool = True
    description: str = ""


class GamesConfig(BaseModel):
    dir: str = "games"
    default: str | None = None


class UnityConfig(BaseModel):
    udp_track_host: str = "127.0.0.1"
    udp_track_port: int = 51001
    ws_path: str = "/ws/unity"


class PathsConfig(BaseModel):
    data: str = "data"
    logs: str = "data/logs"
    models: str = "models"


class UiConfig(BaseModel):
    languages: list[str] = Field(default_factory=lambda: ["en", "th", "zh"])
    default_language: str = "en"


class ControllerConfig(BaseModel):
    """Android tablet controller (web app). The ONLY listener that is reachable from the LAN."""

    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 8780
    advertise_host: str | None = None  # LAN address shown to users; auto-detected when null
    pairing: bool = True            # tablets must pair once with the PIN shown on the PC
    trust_localhost: bool = True    # browsers on this PC need no pairing
    pin_ttl_s: int = 600
    heartbeat_timeout_s: float = 4.0  # a tablet that stops talking this long counts as gone
    stop_on_controller_loss: bool = True


class PlatformConfig(BaseModel):
    host: str = "127.0.0.1"
    bus: BusConfig = Field(default_factory=BusConfig)
    services: dict[str, ServiceSpec] = Field(default_factory=dict)
    games: GamesConfig = Field(default_factory=GamesConfig)
    unity: UnityConfig = Field(default_factory=UnityConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    ui: UiConfig = Field(default_factory=UiConfig)
    controller: ControllerConfig = Field(default_factory=ControllerConfig)

    def path(self, relative: str) -> Path:
        return repo_root() / relative


@lru_cache(maxsize=1)
def platform_config() -> PlatformConfig:
    cfg = PlatformConfig.model_validate(load_yaml(ROOT_MARKER))
    bus_override = os.environ.get("DROPSHOT_BUS_URL")
    if bus_override:
        cfg.bus.url = bus_override
    return cfg
