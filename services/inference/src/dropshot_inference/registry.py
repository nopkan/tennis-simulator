"""Model plugin registry.

To add a model: create ``plugins/<name>.py`` with a ``ModelPlugin`` subclass decorated with
``@register``. Put weights in ``models/<name>/`` (gitignored) and document their source in
models/README.md. Any service or game can then call it:

    REST: POST http://127.0.0.1:8730/infer/<name>   {...json...}
    Bus : request  inference.<name>                   {...json...}
"""

from __future__ import annotations

import importlib
import pkgutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from dropshot_platform.config import platform_config, repo_root

_REGISTRY: dict[str, type["ModelPlugin"]] = {}


class ModelPlugin(ABC):
    name: str = ""
    description: str = ""

    def __init__(self, device: Any) -> None:
        self.device = device

    @property
    def weights_dir(self) -> Path:
        return repo_root() / platform_config().paths.models / self.name

    @abstractmethod
    def load(self) -> None:
        """Load weights onto ``self.device``. Called once, in a worker thread."""

    @abstractmethod
    def infer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Run one request. Called in a worker thread; must be thread-safe or the caller locks."""


def register(cls: type[ModelPlugin]) -> type[ModelPlugin]:
    if not cls.name:
        raise ValueError(f"{cls.__name__} needs a name")
    _REGISTRY[cls.name] = cls
    return cls


def discover() -> dict[str, type[ModelPlugin]]:
    from . import plugins

    for mod in pkgutil.iter_modules(plugins.__path__):
        importlib.import_module(f"{plugins.__name__}.{mod.name}")
    return dict(_REGISTRY)
