"""Thin typed wrapper around NATS (the local message bus).

Subjects are documented in contracts/README.md. Payloads are UTF-8 JSON produced from
``dropshot_platform.events`` models.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import nats
from nats.aio.client import Client as NatsClient
from nats.aio.msg import Msg
from pydantic import BaseModel, ValidationError

from .config import platform_config

log = logging.getLogger("dropshot.bus")

M = TypeVar("M", bound=BaseModel)


class Bus:
    def __init__(self, name: str, url: str | None = None) -> None:
        self.name = name
        self.url = url or platform_config().bus.url
        self._nc: NatsClient | None = None
        self._subs: list[Any] = []

    @property
    def nc(self) -> NatsClient:
        if self._nc is None:
            raise RuntimeError("Bus is not connected")
        return self._nc

    @property
    def connected(self) -> bool:
        return self._nc is not None and self._nc.is_connected

    async def connect(self) -> None:
        async def on_disconnect() -> None:
            log.warning("[%s] bus disconnected", self.name)

        async def on_reconnect() -> None:
            log.info("[%s] bus reconnected", self.name)

        self._nc = await nats.connect(
            self.url,
            name=self.name,
            max_reconnect_attempts=-1,
            reconnect_time_wait=0.5,
            disconnected_cb=on_disconnect,
            reconnected_cb=on_reconnect,
        )
        log.info("[%s] connected to %s", self.name, self.url)

    async def close(self) -> None:
        if self._nc is not None:
            try:
                await self._nc.drain()
            except Exception:  # noqa: BLE001 - best effort on shutdown
                pass
            self._nc = None

    # ------------------------------------------------------------------ publish

    @staticmethod
    def encode(payload: BaseModel | dict[str, Any]) -> bytes:
        if isinstance(payload, BaseModel):
            return payload.model_dump_json().encode("utf-8")
        return json.dumps(payload, separators=(",", ":")).encode("utf-8")

    async def publish(self, subject: str, payload: BaseModel | dict[str, Any]) -> None:
        if isinstance(payload, BaseModel) and hasattr(payload, "source") and not payload.source:
            payload.source = self.name  # type: ignore[attr-defined]
        await self.nc.publish(subject, self.encode(payload))

    async def publish_event(self, event: BaseModel) -> None:
        subject = getattr(event, "SUBJECT", "")
        if not subject:
            raise ValueError(f"{type(event).__name__} has no fixed SUBJECT; use publish()")
        await self.publish(subject, event)

    async def request(
        self, subject: str, payload: BaseModel | dict[str, Any], timeout: float = 2.0
    ) -> dict[str, Any]:
        msg = await self.nc.request(subject, self.encode(payload), timeout=timeout)
        return json.loads(msg.data)

    # ------------------------------------------------------------------ subscribe

    async def subscribe_raw(
        self, subject: str, handler: Callable[[str, dict[str, Any], Msg], Awaitable[None]]
    ) -> None:
        async def _cb(msg: Msg) -> None:
            try:
                data = json.loads(msg.data) if msg.data else {}
            except json.JSONDecodeError:
                log.warning("[%s] dropped non-JSON message on %s", self.name, msg.subject)
                return
            try:
                await handler(msg.subject, data, msg)
            except Exception:  # noqa: BLE001 - never let one handler kill the subscription
                log.exception("[%s] handler error on %s", self.name, msg.subject)

        self._subs.append(await self.nc.subscribe(subject, cb=_cb))

    async def subscribe(
        self,
        subject: str,
        model: type[M],
        handler: Callable[[M, Msg], Awaitable[None]],
    ) -> None:
        async def _typed(_subject: str, data: dict[str, Any], msg: Msg) -> None:
            try:
                event = model.model_validate(data)
            except ValidationError as exc:
                log.warning("[%s] invalid %s on %s: %s", self.name, model.__name__, _subject, exc)
                return
            await handler(event, msg)

        await self.subscribe_raw(subject, _typed)

    async def reply(self, msg: Msg, payload: BaseModel | dict[str, Any]) -> None:
        if msg.reply:
            await self.nc.publish(msg.reply, self.encode(payload))
