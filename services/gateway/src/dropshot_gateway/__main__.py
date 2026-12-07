"""Gateway entry point: ``python -m dropshot_gateway``.

Operator dashboard:  http://127.0.0.1:8700/            (this PC only)
Tablet controller:   http://<pc-lan-ip>:8780/          (API for the Android app + install page;
                                                        see controller.py; pairing required)
Unity reliable link: ws://127.0.0.1:8700/ws/unity      (JSON: {"subject": ..., "data": {...}})
Unity track stream:  UDP 127.0.0.1:51001               (one track.update JSON per datagram)

Unity -> gateway messages:
    {"op": "publish", "subject": "game.<id>.result" | "game.<id>.<x>" | "session.control", "data": {...}}
    {"op": "machine", "data": <MachineCommand>}      -> reply {"subject": "machine.ack", "data": ...}
    {"op": "tracks", "enabled": true}               -> also receive track.update over the WebSocket
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import socket
import time
from typing import Any

import segno
from fastapi import Body, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from dropshot_platform import i18n
from dropshot_platform.events import GameActivated, GamesControl, MachineCommand, SessionControl, TrackUpdate, new_id
from dropshot_platform.games import discover_games

from . import controller, core
from .core import cfg, health, recent, state, svc, track_clients, unity_clients

FORWARD_TO_UNITY = (
    "vision.shot.handoff",
    "machine.status",
    "machine.ack",
    "platform.games.active",
    "platform.ui.state",
    "session.control",
    "game.>",
)
FORWARD_TO_CONTROLLERS = {"machine.status", "platform.games.active", "platform.ui.state", "session.control"}
UNITY_MAY_PUBLISH = ("game.", "session.control")

udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
UDP_TARGET = (cfg.unity.udp_track_host, cfg.unity.udp_track_port)


async def send_unity(message: dict[str, Any], clients: set[WebSocket] | None = None) -> None:
    text = json.dumps(message, separators=(",", ":"))
    for ws in list(clients if clients is not None else unity_clients):
        try:
            await ws.send_text(text)
        except Exception:  # noqa: BLE001
            unity_clients.discard(ws)
            track_clients.discard(ws)


@svc.on_startup
async def startup(bus) -> None:
    async def on_health(subject: str, data: dict[str, Any], _msg) -> None:
        name = data.get("service", subject.rsplit(".", 1)[-1])
        health[name] = data | {"_seen": time.monotonic()}
        pending = state["pending_session_game"]
        if pending and name == f"game-{pending}" and data.get("status") == "ok" and state["active_game"] == pending:
            state["pending_session_game"] = None  # the game a tablet picked is up: start its session
            await bus.publish_event(SessionControl(action="start", session_id=new_id("session-"), game_id=pending))

    async def on_forward(subject: str, data: dict[str, Any], _msg) -> None:
        to_controllers = subject in FORWARD_TO_CONTROLLERS  # the tablet is a controller: no game.* visuals
        if subject == "platform.games.active":
            changed = data.get("game_id") != state["active_game"]
            state["active_game"] = data.get("game_id")
            state["unity_package"] = data.get("unity_package")
            if not changed:
                return  # periodic re-announce; don't spam Unity, tablets or the event log
        elif subject in ("machine.status", "platform.ui.state") or subject.endswith(".state"):
            if subject == "machine.status":
                state["machine"] = data
            await send_unity({"subject": subject, "data": data})
            if to_controllers:
                await controller.broadcast(subject, data)
            return  # frequent state snapshots: not interesting for the event log
        elif subject == "session.control":
            state["session_id"] = data.get("session_id") if data.get("action") in ("start", "resume") else None
        recent.appendleft({"subject": subject, "data": data, "t": time.time()})
        await send_unity({"subject": subject, "data": data})
        if to_controllers:
            await controller.broadcast(subject, data)

    async def on_track(subject: str, data: dict[str, Any], _msg) -> None:
        with contextlib.suppress(OSError):
            udp.sendto(json.dumps(data, separators=(",", ":")).encode(), UDP_TARGET)
        if track_clients:
            await send_unity({"subject": subject, "data": data}, track_clients)

    await bus.subscribe_raw("platform.health.*", on_health)
    for subject in FORWARD_TO_UNITY:
        await bus.subscribe_raw(subject, on_forward)
    await bus.subscribe_raw(TrackUpdate.SUBJECT, on_track)

    if cfg.controller.enabled:
        svc.spawn(controller.serve())
        svc.spawn(controller.heartbeat_watchdog())
        svc.spawn(pin_watcher())
        svc.details["controller_url"] = core.controller_url()
    await core.publish_ui_state()


@svc.on_shutdown
async def shutdown(_bus) -> None:
    await controller.shutdown()


async def pin_watcher() -> None:
    """The pairing PIN expires and rotates; tell the projector when it does."""
    shown = core.pairing.current_pin()
    while True:
        await asyncio.sleep(2.0)
        pin = core.pairing.current_pin()
        if pin != shown:
            shown = pin
            with contextlib.suppress(Exception):
                await core.publish_ui_state()


# ----------------------------------------------------------------------------- dashboard + status


@svc.app.get("/")
async def index() -> FileResponse:
    return FileResponse(core.STATIC / "index.html")


@svc.app.get("/api/status")
async def status() -> dict[str, Any]:
    now = time.monotonic()
    services = {}
    for name, spec in cfg.services.items():
        h = health.get(name)
        alive = h is not None and now - h["_seen"] < 6.0
        services[name] = {
            "status": h["status"] if alive else "down",
            "port": spec.port,
            "details": h.get("details", {}) if alive else {},
            "description": spec.description,
        }
    game = state["active_game"]
    game_health = health.get(f"game-{game}") if game else None
    return {
        "services": services,
        "active_game": game,
        "game_status": (game_health or {}).get("status", "down") if game else None,
        "game_details": (game_health or {}).get("details", {}),
        "machine": state["machine"],
        "session_id": state["session_id"],
        "unity_clients": len(unity_clients),
        "controllers": core.live_controllers(),
        "language": core.ui["language"],
    }


@svc.app.get("/api/events")
async def events() -> list[dict[str, Any]]:
    return list(recent)


# ----------------------------------------------------------------------------- language


@svc.app.get("/api/ui")
async def get_ui() -> dict[str, Any]:
    return core.ui_state(include_pin=True).model_dump()


@svc.app.post("/api/ui")
async def set_ui(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    core.set_language(str(body.get("language", "")))
    await core.publish_ui_state()
    return core.ui_state(include_pin=True).model_dump()


@svc.app.get("/api/i18n/{language}")
async def strings(language: str) -> dict[str, str]:
    try:
        return i18n.catalog(language)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ----------------------------------------------------------------------------- tablet pairing (operator side)


@svc.app.get("/api/controller/pairing")
async def pairing_info() -> dict[str, Any]:
    return {
        "enabled": cfg.controller.enabled,
        "pairing": cfg.controller.pairing,
        "url": core.controller_url(),
        "pin": core.pairing.current_pin() if cfg.controller.pairing else None,
        "expires_in_s": round(core.pairing.pin_expires_in()),
        "connected": core.live_controllers(),
    }


@svc.app.post("/api/controller/pairing/rotate")
async def pairing_rotate() -> dict[str, Any]:
    core.pairing.rotate_pin()
    await core.publish_ui_state()
    return await pairing_info()


@svc.app.get("/api/controller/qr.png")
async def pairing_qr() -> Response:
    """QR for the tablet camera: the install page (get the app / open it) with the current PIN in
    the fragment (fragments never leave the tablet, so the PIN is not sent in any request line)."""
    target = core.controller_url()
    if cfg.controller.pairing:
        target += f"#pin={core.pairing.current_pin()}"
    buf = io.BytesIO()
    segno.make(target, error="m").save(buf, kind="png", scale=10, border=2, dark="#0B0F14", light="#FFFFFF")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@svc.app.get("/api/controller/devices")
async def devices() -> dict[str, Any]:
    live: dict[str, int] = {}
    for info in core.controller_clients.values():
        live[info["device"]] = live.get(info["device"], 0) + 1
    return {
        "devices": [d | {"connected": live.get(d["id"], 0)} for d in core.pairing.listing()],
        "local_connections": live.get("local", 0),
    }


@svc.app.delete("/api/controller/devices/{device_id}")
async def revoke_device(device_id: str) -> dict[str, Any]:
    if not core.pairing.revoke(device_id):
        raise HTTPException(status_code=404, detail=f"unknown device {device_id}")
    for ws, info in list(core.controller_clients.items()):
        if info["device"] == device_id:
            await controller.drop_controller(ws, reason="revoked")
    return {"revoked": device_id}


# ----------------------------------------------------------------------------- art (dashboard previews)


@svc.app.get("/art/shared/{path:path}")
async def shared_art(path: str) -> FileResponse:
    return core.file_response(core.SHARED_ART, path, core.ART_TYPES)


@svc.app.get("/art/games/{game_id}/{path:path}")
async def game_art(game_id: str, path: str) -> FileResponse:
    manifest = discover_games().get(game_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="not found")
    return core.file_response(manifest.art_dir, path, core.ART_TYPES)


# ----------------------------------------------------------------------------- games + sessions


@svc.app.get("/api/games")
async def games() -> list[dict[str, Any]]:
    return [
        {
            "id": m.id,
            "name": m.name,
            "description": m.description,
            "version": m.version,
            "port": m.service.port,
            "unity_package": m.unity.package,
            "may_request_feeds": m.machine.may_request_feeds,
            "listed": m.listed,
            "order": m.order,
            "active": m.id == state["active_game"],
        }
        for m in sorted(discover_games().values(), key=lambda g: (g.order, g.id))
    ]


@svc.app.post("/api/games/{game_id}/start")
async def start_game(game_id: str) -> dict[str, Any]:
    if game_id not in discover_games():
        raise HTTPException(status_code=404, detail=f"unknown game {game_id}")
    await svc.bus.publish_event(GamesControl(action="start", game_id=game_id))
    return {"requested": game_id}


@svc.app.post("/api/games/stop")
async def stop_game() -> dict[str, Any]:
    state["pending_session_game"] = None
    await svc.bus.publish_event(GamesControl(action="stop"))
    return {"requested": None}


@svc.app.post("/api/session/{action}")
async def session(action: str) -> dict[str, Any]:
    if action not in ("start", "pause", "resume", "end"):
        raise HTTPException(status_code=400, detail="action must be start|pause|resume|end")
    session_id = state["session_id"] if action != "start" else new_id("session-")
    if session_id is None:
        raise HTTPException(status_code=409, detail="no active session")
    event = SessionControl(action=action, session_id=session_id, game_id=state["active_game"])  # type: ignore[arg-type]
    await svc.bus.publish_event(event)
    return event.model_dump()


# ----------------------------------------------------------------------------- proxies


@svc.app.get("/api/machine/status")
async def machine_status() -> Any:
    return await core.proxy("GET", "machine", "/status")


@svc.app.get("/api/machine/scan")
async def machine_scan() -> Any:
    return await core.proxy("GET", "machine", "/scan", timeout=20)


@svc.app.get("/api/machine/frames")
async def machine_frames() -> Any:
    return await core.proxy("GET", "machine", "/frames")


@svc.app.post("/api/machine/{action}")
async def machine_action(action: str, body: dict[str, Any] = Body(default_factory=dict)) -> Any:
    allowed = {"connect", "disconnect", "arm", "disarm", "clear-fault", "command"}
    if action not in allowed:
        raise HTTPException(status_code=404, detail=f"unknown machine action {action}")
    return await core.proxy("POST", "machine", f"/{action}", body, timeout=30)


@svc.app.post("/api/machine/simulate/fault")
async def machine_sim_fault(body: dict[str, Any] = Body(default_factory=dict)) -> Any:
    return await core.proxy("POST", "machine", "/simulate/fault", body)


@svc.app.post("/api/vision/synthetic-shot")
async def synthetic_shot(body: dict[str, Any] = Body(default_factory=dict)) -> Any:
    return await core.proxy("POST", "vision", "/synthetic/shot", body)


@svc.app.get("/api/inference/gpu")
async def inference_gpu() -> Any:
    return await core.proxy("GET", "inference", "/gpu")


@svc.app.post("/api/inference/{name}")
async def inference_run(name: str, body: dict[str, Any] = Body(default_factory=dict)) -> Any:
    return await core.proxy("POST", "inference", f"/infer/{name}", body, timeout=60)


@svc.app.get("/api/games/{game_id}/state")
async def game_state(game_id: str) -> Any:
    return await core.proxy("GET", core.game_url(game_id), "/state", timeout=3)


# ----------------------------------------------------------------------------- Unity bridge


@svc.app.websocket(cfg.unity.ws_path)
async def unity_ws(ws: WebSocket) -> None:
    await ws.accept()
    unity_clients.add(ws)
    hello = {
        "active_game": state["active_game"],
        "unity_package": state["unity_package"],
        "session_id": state["session_id"],
        "udp_track_port": cfg.unity.udp_track_port,
        "room": core.room_info(),
        "ui": core.ui_state(include_pin=True).model_dump(),
        "games": core.player_games(),
    }
    await ws.send_text(json.dumps({"subject": "platform.hello", "data": hello}))
    if state["active_game"] is not None:
        await ws.send_text(
            json.dumps({"subject": GameActivated.SUBJECT, "data": {"game_id": state["active_game"], "unity_package": state["unity_package"]}})
        )
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            op = msg.get("op")
            if op == "publish":
                subject = str(msg.get("subject", ""))
                if not subject.startswith(UNITY_MAY_PUBLISH):
                    await ws.send_text(json.dumps({"subject": "platform.error", "data": {"error": f"Unity may not publish {subject}"}}))
                    continue
                await svc.bus.publish(subject, msg.get("data") or {})
            elif op == "machine":
                try:
                    cmd = MachineCommand.model_validate(msg.get("data") or {})
                    ack = await svc.bus.request(MachineCommand.SUBJECT, cmd, timeout=3.0)
                except Exception as exc:  # noqa: BLE001
                    ack = {"accepted": False, "reason": str(exc)}
                await ws.send_text(json.dumps({"subject": "machine.ack", "data": ack}))
            elif op == "tracks":
                (track_clients.add if msg.get("enabled") else track_clients.discard)(ws)
    except WebSocketDisconnect:
        pass
    finally:
        unity_clients.discard(ws)
        track_clients.discard(ws)


if __name__ == "__main__":
    svc.run()
