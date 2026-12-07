"""Standard runtime for every Drop Shot microservice (platform services and games).

Usage in a service's ``__main__.py``::

    from dropshot_platform.service import DropShotService

    svc = DropShotService("machine")

    @svc.on_startup
    async def start(bus): ...

    svc.run()

Every service gets:
- a FastAPI app bound to 127.0.0.1 on its configured port (``GET /health``)
- a connected ``Bus``
- a 2 s heartbeat on ``platform.health.<name>``
- graceful shutdown on Ctrl+C / Ctrl+Break / ``platform.shutdown``
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI

from .bus import Bus
from .config import platform_config, repo_root
from .events import SHUTDOWN_SUBJECT, ServiceHealth

Hook = Callable[[Bus], Awaitable[None]]


def setup_logging(name: str) -> None:
    """Log to stdout. Under the supervisor, stdout already goes to data/logs/<name>.log;
    when run by hand we also write that file so logs live in one place."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if not os.environ.get("DROPSHOT_SUPERVISED"):
        logs = repo_root() / platform_config().paths.logs
        logs.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(logs / f"{name}.manual.log", encoding="utf-8"))
    logging.basicConfig(
        level=os.environ.get("DROPSHOT_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )


class DropShotService:
    def __init__(self, name: str, port: int | None = None, title: str | None = None) -> None:
        self.name = name
        env_port = os.environ.get("DROPSHOT_PORT")
        cfg = platform_config()
        if port is None and env_port:
            port = int(env_port)
        if port is None and name in cfg.services:
            port = cfg.services[name].port
        if port is None:
            raise ValueError(f"No port configured for service '{name}'")
        self.port = port
        self.host = cfg.host
        self.bus = Bus(name)
        self.status: str = "starting"
        self.details: dict[str, Any] = {}
        self._startup: list[Hook] = []
        self._shutdown: list[Hook] = []
        self._tasks: list[asyncio.Task] = []
        self._server: uvicorn.Server | None = None
        self.log = logging.getLogger(f"dropshot.{name}")
        self.app = FastAPI(title=title or f"dropshot-{name}", lifespan=self._lifespan)
        self.app.add_api_route("/health", self._health, methods=["GET"])

    # ------------------------------------------------------------------ hooks

    def on_startup(self, fn: Hook) -> Hook:
        self._startup.append(fn)
        return fn

    def on_shutdown(self, fn: Hook) -> Hook:
        self._shutdown.append(fn)
        return fn

    def spawn(self, coro: Awaitable[Any]) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._tasks.append(task)
        return task

    # ------------------------------------------------------------------ internals

    def health(self) -> ServiceHealth:
        return ServiceHealth(
            service=self.name,
            status=self.status,  # type: ignore[arg-type]
            port=self.port,
            pid=os.getpid(),
            details=self.details,
            source=self.name,
        )

    async def _health(self) -> dict[str, Any]:
        return self.health().model_dump() | {"bus_connected": self.bus.connected}

    async def _heartbeat(self) -> None:
        while True:
            if self.bus.connected:
                with contextlib.suppress(Exception):
                    await self.bus.publish(ServiceHealth.subject_for(self.name), self.health())
            await asyncio.sleep(2.0)

    async def _on_shutdown_msg(self, *_: Any) -> None:
        self.log.info("platform.shutdown received")
        if self._server is not None:
            self._server.should_exit = True

    @asynccontextmanager
    async def _lifespan(self, _app: FastAPI):
        await self.bus.connect()
        await self.bus.subscribe_raw(SHUTDOWN_SUBJECT, self._on_shutdown_msg)
        for hook in self._startup:
            await hook(self.bus)
        if self.status == "starting":
            self.status = "ok"
        self.spawn(self._heartbeat())
        self.log.info("%s listening on http://%s:%s", self.name, self.host, self.port)
        try:
            yield
        finally:
            for hook in reversed(self._shutdown):
                try:
                    await hook(self.bus)
                except Exception:  # noqa: BLE001
                    self.log.exception("shutdown hook failed")
            for task in self._tasks:
                task.cancel()
            await self.bus.close()
            self.log.info("%s stopped", self.name)

    def run(self) -> None:
        setup_logging(self.name)
        config = uvicorn.Config(
            self.app, host=self.host, port=self.port, log_level="warning", lifespan="on"
        )
        self._server = uvicorn.Server(config)
        self._server.run()
