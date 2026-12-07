"""Machine controller: the only place that decides whether a frame may be sent.

Safety rules (master context section 13.3):
- ``stop`` is always allowed and is sent on startup, shutdown, disarm, arm expiry,
  fault, BLE loss/reconnect and whenever the active game changes.
- ``start`` requires: connected, operator-armed (not expired), no uncleared fault, and -
  for bus requests - the requester is the active game and its manifest allows feeds.
- Arming is only possible through the operator REST API, never from the bus.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from dropshot_platform.events import MachineAck, MachineCommand, MachineFault, MachineStatus

from . import protocol
from .backends import MachineBackend

log = logging.getLogger("dropshot.machine")

StatusPublisher = Callable[[MachineStatus], Awaitable[None]]


class SafetyError(Exception):
    pass


class MachineController:
    def __init__(
        self, backend: MachineBackend, safety: dict, defaults: dict, start_variant: str | int = "auto"
    ) -> None:
        self.backend = backend
        self.safety = safety
        self.start_variant_cfg = start_variant
        self.armed_until: float | None = None
        self.running = False
        self.battery_raw: int | None = None
        self.fault: MachineFault | None = None
        self.active_game: str | None = None
        self.active_game_may_feed = False
        self.settings: dict[str, int | None] = {
            "speed_level": defaults.get("speed_level"),
            "frequency_level": defaults.get("frequency_level"),
            "spin": defaults.get("spin"),
            "aim_lr": None,
            "aim_ud": None,
            "start_variant": None,
        }
        self.publisher: StatusPublisher | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        backend.on_notify = self._on_notify
        backend.on_disconnect = self._on_disconnect

    # ------------------------------------------------------------------ state

    @property
    def armed(self) -> bool:
        if self.armed_until is None:
            return False
        if time.monotonic() > self.armed_until:
            return False
        return True

    def status(self) -> MachineStatus:
        return MachineStatus(
            backend=self.backend.kind,  # type: ignore[arg-type]
            connected=self.backend.connected,
            device_name=self.backend.device_name,
            device_address=self.backend.device_address,
            armed=self.armed,
            running=self.running,
            battery_raw=self.battery_raw,
            last_fault=self.fault,
            settings=self.settings,
            source="machine",
        )

    async def publish(self) -> None:
        if self.publisher:
            await self.publisher(self.status())

    # ------------------------------------------------------------------ backend callbacks

    def _on_notify(self, data: bytes) -> None:
        note = protocol.parse_notification(data)
        if note.kind == "battery":
            self.battery_raw = note.value
        elif note.kind == "fault":
            self.fault = MachineFault(code=note.value or -1, text=note.fault_text or "fault")
            log.error("MACHINE FAULT %s: %s", note.value, note.fault_text)
            self.running = False
            if self.safety.get("stop_on_fault", True):
                self._schedule(self.stop(reason="fault"))
        else:
            log.debug("notify %s", protocol.hexstr(data))
        self._schedule(self.publish())

    def _on_disconnect(self) -> None:
        self.running = False
        self.armed_until = None  # operator must re-arm after any connection loss
        self._schedule(self.publish())

    def _schedule(self, coro: Awaitable) -> None:
        loop = self._loop or asyncio.get_event_loop()
        loop.call_soon_threadsafe(lambda: asyncio.ensure_future(coro))

    def bind_loop(self) -> None:
        self._loop = asyncio.get_running_loop()

    # ------------------------------------------------------------------ operator actions

    async def connect(self, address: str | None = None) -> None:
        await self.backend.connect(address)
        if self.safety.get("stop_on_startup", True):
            await self.stop(reason="connect")
        await self.backend.write(protocol.query_power())
        await self.publish()

    async def disconnect(self) -> None:
        if self.backend.connected:
            await self.stop(reason="disconnect")
        await self.backend.disconnect()
        await self.publish()

    async def arm(self) -> None:
        if not self.backend.connected:
            raise SafetyError("cannot arm: machine not connected")
        if self.fault is not None:
            raise SafetyError("cannot arm: clear the machine fault first")
        self.armed_until = time.monotonic() + float(self.safety.get("arm_timeout_s", 1800))
        log.warning("machine ARMED by operator")
        await self.publish()

    async def disarm(self, reason: str = "operator") -> None:
        self.armed_until = None
        log.warning("machine disarmed (%s)", reason)
        await self.stop(reason=f"disarm:{reason}")

    async def clear_fault(self) -> None:
        self.fault = None
        await self.publish()

    async def stop(self, reason: str = "") -> None:
        if self.backend.connected:
            try:
                await self.backend.write(protocol.stop())
            except Exception:  # noqa: BLE001 - stop is best effort; status shows connection state
                log.exception("failed to send STOP")
        self.running = False
        log.info("STOP sent (%s)", reason)
        await self.publish()

    async def set_active_game(self, game_id: str | None, may_feed: bool) -> None:
        if game_id != self.active_game:
            if self.running:
                await self.stop(reason=f"game change {self.active_game} -> {game_id}")
            self.active_game = game_id
        self.active_game_may_feed = may_feed

    async def watchdog(self) -> None:
        """Stop feeding when arming expires."""
        was_armed = False
        while True:
            now_armed = self.armed
            if was_armed and not now_armed:
                await self.disarm(reason="arm timeout")
            was_armed = now_armed
            await asyncio.sleep(1.0)

    # ------------------------------------------------------------------ commands

    async def execute(self, cmd: MachineCommand, from_bus: bool) -> MachineAck:
        try:
            await self._execute(cmd, from_bus)
            ack = MachineAck(command_event_id=cmd.event_id, accepted=True, source="machine")
        except (SafetyError, ValueError, ConnectionError) as exc:
            log.warning("command %s refused: %s", cmd.action, exc)
            ack = MachineAck(command_event_id=cmd.event_id, accepted=False, reason=str(exc), source="machine")
        await self.publish()
        return ack

    async def _execute(self, cmd: MachineCommand, from_bus: bool) -> None:
        if cmd.action == "stop":
            await self.stop(reason=f"command from {cmd.requested_by}")
            return
        if not self.backend.connected:
            raise ConnectionError("machine not connected")
        if from_bus and cmd.requested_by != self.active_game:
            raise SafetyError(f"only the active game ({self.active_game}) may command the machine")

        write = self.backend.write
        if cmd.action == "start":
            if self.safety.get("arm_required", True) and not self.armed:
                raise SafetyError("machine is not armed by the operator")
            if self.fault is not None:
                raise SafetyError(f"uncleared fault: {self.fault.text}")
            if from_bus and not self.active_game_may_feed:
                raise SafetyError(f"game {self.active_game} is not allowed to request feeds (game.yaml)")
            variant = self._start_variant()
            await write(protocol.start_feed(variant))
            await write(protocol.apply_settings())  # vendor follows the start frame with 0x66
            self.running = True
            self.settings["start_variant"] = variant
        elif cmd.action == "set_speed":
            await write(protocol.set_speed(_require(cmd.level, "level")))
            await write(protocol.apply_settings())
            self.settings["speed_level"] = cmd.level
        elif cmd.action == "set_frequency":
            await write(protocol.set_frequency(_require(cmd.level, "level")))
            await write(protocol.apply_settings())
            self.settings["frequency_level"] = cmd.level
        elif cmd.action == "set_spin":
            await write(protocol.set_spin(_require(cmd.spin, "spin")))
            self.settings["spin"] = cmd.spin
        elif cmd.action == "aim":
            lr, ud = _require(cmd.aim_lr, "aim_lr"), _require(cmd.aim_ud, "aim_ud")
            await write(protocol.aim(lr, ud))
            await write(protocol.apply_settings())
            self.settings["aim_lr"], self.settings["aim_ud"] = lr, ud
        elif cmd.action == "query_power":
            await write(protocol.query_power())
        else:  # pragma: no cover - Literal type prevents this
            raise ValueError(f"unknown action {cmd.action}")


    def _start_variant(self) -> int:
        cfg = self.start_variant_cfg
        if cfg in (6, 8, "6", "8"):
            return int(cfg)
        variant = protocol.start_variant_for_name(self.backend.device_name)
        if variant is None:
            raise SafetyError(
                f"cannot tell firmware variant from BLE name {self.backend.device_name!r}; "
                "set protocol.start_variant to 6 or 8 in config/machine.yaml"
            )
        return variant


def _require(value: int | None, name: str) -> int:
    if value is None:
        raise ValueError(f"{name} is required")
    return value
