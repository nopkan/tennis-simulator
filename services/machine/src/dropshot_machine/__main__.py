"""Machine service entry point: ``python -m dropshot_machine``.

Operator REST (proxied by the gateway dashboard):
    GET  /status            current MachineStatus
    GET  /scan              list nearby BLE devices (PUSUN first)
    POST /connect           {"address": optional}
    POST /disconnect
    POST /arm | /disarm | /clear-fault
    POST /command           MachineCommand (operator; still needs arm for start)
    POST /simulate/fault    {"code": 1|2|3}  (simulated backend only)

Bus:
    request  machine.command  -> MachineAck   (games; only the active game may command)
    publish  machine.status   every 1 s and on change
"""

from __future__ import annotations

from typing import Any

from fastapi import Body, HTTPException

from dropshot_platform.config import load_yaml
from dropshot_platform.events import GameActivated, MachineCommand
from dropshot_platform.games import discover_games
from dropshot_platform.service import DropShotService

from .backends import BleBackend, SimulatedBackend
from .controller import MachineController, SafetyError

svc = DropShotService("machine")
cfg = load_yaml("config/machine.yaml")
backend = BleBackend(cfg.get("ble", {}) | cfg.get("safety", {})) if cfg.get("backend") == "ble" else SimulatedBackend()
controller = MachineController(
    backend,
    cfg.get("safety", {}),
    cfg.get("defaults", {}),
    start_variant=cfg.get("protocol", {}).get("start_variant", "auto"),
)


async def _publish_status(status) -> None:
    if svc.bus.connected:
        await svc.bus.publish_event(status)
    svc.details = {
        "backend": status.backend,
        "connected": status.connected,
        "armed": status.armed,
        "running": status.running,
        "fault": status.last_fault.text if status.last_fault else None,
    }


@svc.on_startup
async def startup(bus) -> None:
    controller.bind_loop()
    controller.publisher = _publish_status

    async def on_command(cmd: MachineCommand, msg) -> None:
        ack = await controller.execute(cmd, from_bus=True)
        await bus.reply(msg, ack)

    async def on_game(event: GameActivated, _msg) -> None:
        may_feed = False
        if event.game_id:
            manifest = discover_games().get(event.game_id)
            may_feed = bool(manifest and manifest.machine.may_request_feeds)
        await controller.set_active_game(event.game_id, may_feed)

    await bus.subscribe(MachineCommand.SUBJECT, MachineCommand, on_command)
    await bus.subscribe(GameActivated.SUBJECT, GameActivated, on_game)

    if backend.kind == "simulated":
        await controller.connect()

    async def status_loop() -> None:
        import asyncio

        while True:
            await controller.publish()
            await asyncio.sleep(1.0)

    svc.spawn(status_loop())
    svc.spawn(controller.watchdog())


@svc.on_shutdown
async def shutdown(_bus) -> None:
    if cfg.get("safety", {}).get("stop_on_shutdown", True):
        await controller.stop(reason="service shutdown")
    await backend.disconnect()


def _guard(exc: Exception) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


@svc.app.get("/status")
async def get_status() -> dict[str, Any]:
    return controller.status().model_dump()


@svc.app.get("/scan")
async def scan(timeout: float = 6.0) -> list[dict[str, Any]]:
    return await backend.scan(timeout)


@svc.app.post("/connect")
async def connect(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    try:
        await controller.connect(body.get("address"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return controller.status().model_dump()


@svc.app.post("/disconnect")
async def disconnect() -> dict[str, Any]:
    await controller.disconnect()
    return controller.status().model_dump()


@svc.app.post("/arm")
async def arm() -> dict[str, Any]:
    try:
        await controller.arm()
    except SafetyError as exc:
        raise _guard(exc) from exc
    return controller.status().model_dump()


@svc.app.post("/disarm")
async def disarm() -> dict[str, Any]:
    await controller.disarm()
    return controller.status().model_dump()


@svc.app.post("/clear-fault")
async def clear_fault() -> dict[str, Any]:
    await controller.clear_fault()
    return controller.status().model_dump()


@svc.app.post("/command")
async def command(cmd: MachineCommand) -> dict[str, Any]:
    cmd.requested_by = "operator"
    ack = await controller.execute(cmd, from_bus=False)
    if not ack.accepted:
        raise HTTPException(status_code=409, detail=ack.reason)
    return ack.model_dump()


@svc.app.post("/simulate/fault")
async def simulate_fault(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not isinstance(backend, SimulatedBackend):
        raise HTTPException(status_code=400, detail="only available with the simulated backend")
    backend.inject_fault(int(body.get("code", 1)))
    return controller.status().model_dump()


@svc.app.get("/frames")
async def frames() -> list[str]:
    """Last 50 frames written (hex) - for bench verification against the vendor app."""
    return backend.sent


if __name__ == "__main__":
    svc.run()
