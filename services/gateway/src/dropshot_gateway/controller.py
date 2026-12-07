"""Tablet controller API: the ONLY HTTP listener reachable from the LAN (default 0.0.0.0:8780).

The Android tablet runs the Drop Shot Controller app (``apps/controller-android``). It is a
controller only: it picks the game and the language and drives the PUSUN machine. Everything the
player looks at (speed, flight, landing, stats) is on the projector.

This server gives the app a deliberately small API: discovery, pairing, language, game start/stop,
the game's own buttons (``game.yaml`` ``controller.actions``), machine controls and demo shots. It
also serves a one-page installer (``/``) that offers the APK. Operator-only functions (BLE scan,
fault simulation, inference, logs, device revocation) stay on 127.0.0.1:8700.

Auth: a tablet pairs once with the PIN shown on the projector / operator dashboard and then sends
``Authorization: Bearer <token>`` (WebSocket: the same header, or ``?token=``). Clients on this PC are trusted when
``controller.trust_localhost`` is true.

Safety: the app sends a heartbeat every second. If the last tablet goes silent while the machine is
feeding, the gateway sends STOP (``controller.stop_on_controller_loss``).
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import random
import socket
from typing import Any

import uvicorn
from fastapi import Body, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse

from dropshot_platform import i18n
from dropshot_platform.events import GamesControl, MachineCommand, SessionControl, new_id
from dropshot_platform.games import GameManifest, discover_games

from . import core
from .core import cfg, state, svc
from .pairing import PairingError

log = logging.getLogger("dropshot.gateway.controller")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
MACHINE_ACTIONS = {"connect", "arm", "disarm", "clear-fault", "command"}
TABLET_MACHINE_COMMANDS = {"start", "stop", "set_speed", "set_frequency", "set_spin", "aim", "query_power"}

app = FastAPI(title="dropshot-controller", docs_url=None, redoc_url=None, openapi_url=None)


# ----------------------------------------------------------------------------- auth


def _authorize(host: str, token: str | None) -> str:
    if cfg.controller.trust_localhost and host in LOOPBACK:
        return "local"
    if not cfg.controller.pairing:
        return "lan"
    device = core.pairing.verify(token)
    if device is None:
        raise HTTPException(status_code=401, detail="pair this tablet first")
    return device


def require_device(request: Request) -> str:
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else None
    return _authorize(request.client.host if request.client else "", token)


Device = Depends(require_device)


# ----------------------------------------------------------------------------- public: discovery, install page, art


@app.get("/api/discover")
async def discover() -> dict[str, Any]:
    """The app scans the Wi-Fi for this answer. Public, and says nothing secret."""
    return {
        "app": "dropshot",
        "api": core.CONTROLLER_API_VERSION,
        "name": socket.gethostname(),
        "pairing": cfg.controller.pairing,
        "port": cfg.controller.port,
    }


@app.get("/", response_class=HTMLResponse)
async def install_page() -> HTMLResponse:
    """What a tablet sees when it scans the projector's QR code: get the app, then open it.

    The QR puts the PIN in the URL fragment (``#pin=``), which browsers never send to a server.
    The page's script turns it into an ``intent://`` link, so "Open the app" pairs in one tap."""
    strings = i18n.catalog(core.ui["language"])
    t = lambda key, **kw: html.escape(i18n.format_text(strings.get(key, key), **kw))  # noqa: E731
    has_apk = core.CONTROLLER_APK.is_file()
    address = f"{core.lan_ip()}:{cfg.controller.port}"
    download = (
        f'<a class="btn" href="/download/DropShotController.apk" download>{t("install.download")}</a>'
        f'<p class="muted">{t("install.allow")}</p>'
        if has_apk
        else f'<p class="warn">{t("install.not_built")}</p>'
    )
    page = f"""<!doctype html>
<html lang="{html.escape(core.ui['language'])}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t("install.title")}</title>
<style>
 body{{margin:0;font-family:system-ui,"Leelawadee UI","Noto Sans Thai","Microsoft YaHei",sans-serif;background:#0B0F14;color:#E8EEF4;
   display:flex;min-height:100vh;align-items:center;justify-content:center}}
 main{{max-width:560px;padding:32px}} h1{{font-size:30px;margin:0 0 12px}} p{{font-size:18px;line-height:1.5}}
 .muted{{color:#8A99A8;font-size:15px}} .warn{{color:#F5B83D}}
 .btn{{display:block;text-align:center;margin:18px 0 8px;padding:18px;border-radius:14px;background:#C6F432;color:#0B0F14;
   font-weight:700;font-size:20px;text-decoration:none}} .btn.alt{{background:#1C2632;color:#E8EEF4}}
</style></head><body><main>
<h1>{t("install.title")}</h1>
<p>{t("install.text")}</p>
<a class="btn alt" id="open" href="dropshot://pair">{t("install.open")}</a>
{download}
<p class="muted">{t("install.address", address=address)}</p>
</main>
<script>
 const pin = new URLSearchParams(location.hash.slice(1)).get("pin") || "";
 const q = "host=" + encodeURIComponent(location.hostname) + "&port=" + encodeURIComponent(location.port || "80") + (pin ? "&pin=" + pin : "");
 document.getElementById("open").href = "intent://pair?" + q + "#Intent;scheme=dropshot;package={core.ANDROID_PACKAGE};end";
 history.replaceState(null, "", location.pathname);
</script>
</body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


@app.get("/download/DropShotController.apk")
async def download_apk() -> FileResponse:
    if not core.CONTROLLER_APK.is_file():
        raise HTTPException(status_code=404, detail="the controller app has not been built on this PC")
    return FileResponse(
        core.CONTROLLER_APK,
        media_type="application/vnd.android.package-archive",
        filename="DropShotController.apk",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/art/shared/{path:path}")
async def shared_art(path: str) -> FileResponse:
    return core.file_response(core.SHARED_ART, path, core.ART_TYPES)


@app.get("/art/games/{game_id}/{path:path}")
async def game_art(game_id: str, path: str) -> FileResponse:
    manifest = discover_games().get(game_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="not found")
    return core.file_response(manifest.art_dir, path, core.ART_TYPES)


@app.get("/api/i18n/{language}")
async def strings(language: str) -> dict[str, str]:
    try:
        return i18n.catalog(language)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ----------------------------------------------------------------------------- pairing


@app.post("/api/pair")
async def pair(request: Request, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    if not cfg.controller.pairing:
        raise HTTPException(status_code=400, detail="pairing is disabled")
    client = request.client.host if request.client else "?"
    try:
        device_id, token = core.pairing.pair(str(body.get("pin", "")), str(body.get("name", "")), client)
    except PairingError as exc:
        raise HTTPException(status_code=429 if exc.code == "locked" else 403, detail=exc.code) from exc
    log.warning("tablet paired: %s (%s) from %s", device_id, body.get("name"), client)
    await core.publish_ui_state()  # new PIN on the projector
    return {"device_id": device_id, "token": token}


@app.get("/api/me")
async def me(device: str = Device) -> dict[str, Any]:
    name = core.pairing.devices.get(device, {}).get("name", "This PC" if device == "local" else device)
    return {"device_id": device, "name": name}


# ----------------------------------------------------------------------------- bootstrap + UI


def bootstrap(device: str) -> dict[str, Any]:
    return {
        "api": core.CONTROLLER_API_VERSION,
        "device_id": device,
        "ui": core.ui_state(include_pin=False).model_dump(),
        "games": core.player_games(),
        "active_game": state["active_game"],
        "session_id": state["session_id"],
        "machine": state["machine"],
        "vision": {"synthetic": core.vision_is_synthetic()},
    }


@app.get("/api/bootstrap")
async def get_bootstrap(device: str = Device) -> dict[str, Any]:
    return bootstrap(device)


@app.post("/api/ui")
async def set_ui(body: dict[str, Any] = Body(...), _device: str = Device) -> dict[str, Any]:
    core.set_language(str(body.get("language", "")))
    await core.publish_ui_state()
    return core.ui_state(include_pin=False).model_dump()


# ----------------------------------------------------------------------------- games + sessions


def listed_game(game_id: str) -> GameManifest:
    manifest = discover_games().get(game_id)
    if manifest is None or not manifest.listed:
        raise HTTPException(status_code=404, detail=f"unknown game {game_id}")
    return manifest


async def end_session() -> None:
    if state["session_id"]:
        await svc.bus.publish_event(
            SessionControl(action="end", session_id=state["session_id"], game_id=state["active_game"])
        )


@app.post("/api/games/{game_id}/start")
async def start_game(game_id: str, _device: str = Device) -> dict[str, Any]:
    listed_game(game_id)
    if state["active_game"] == game_id:
        if not state["session_id"]:
            await svc.bus.publish_event(SessionControl(action="start", session_id=new_id("session-"), game_id=game_id))
        return {"requested": game_id, "already_active": True}
    await end_session()
    state["pending_session_game"] = game_id  # session starts when the game service is healthy
    await svc.bus.publish_event(GamesControl(action="start", game_id=game_id))
    return {"requested": game_id}


@app.post("/api/games/stop")
async def stop_game(_device: str = Device) -> dict[str, Any]:
    await end_session()
    state["pending_session_game"] = None
    await svc.bus.publish_event(GamesControl(action="stop"))  # machine STOPs on every game change
    return {"requested": None}


@app.post("/api/games/{game_id}/actions/{action_id}")
async def game_action(game_id: str, action_id: str, device: str = Device) -> Any:
    """A button the game declared in game.yaml (controller.actions), or the built-in demo shot."""
    manifest = listed_game(game_id)
    if state["active_game"] != game_id:
        raise HTTPException(status_code=409, detail=f"{game_id} is not the active game")
    if action_id == "demo_shot" and manifest.controller.demo_shot:
        return await demo_shot(game_id)
    if action_id not in {a.id for a in manifest.controller.actions}:
        raise HTTPException(status_code=404, detail=f"{game_id} has no action {action_id}")
    log.info("tablet %s: %s action %s", device, game_id, action_id)
    return await core.proxy("POST", core.game_url(game_id), f"/actions/{action_id}", {}, timeout=5)


async def demo_shot(game_id: str) -> Any:
    """Synthetic shot for trying games before the cameras are installed."""
    if not core.vision_is_synthetic():
        raise HTTPException(status_code=409, detail="cameras are live; demo shots are disabled")
    params: dict[str, Any] | None = None
    with contextlib.suppress(HTTPException):  # a game may suggest believable shots (GET /demo-shot)
        params = await core.proxy("GET", core.game_url(game_id), "/demo-shot", timeout=2)
    if not params:
        params = {
            "speed_kph": round(random.uniform(70, 130), 1),
            "azimuth_deg": round(random.uniform(-8, 8), 1),
            "elevation_deg": round(random.uniform(2, 9), 1),
        }
    body = {k: params[k] for k in ("speed_kph", "azimuth_deg", "elevation_deg")}
    return await core.proxy("POST", "vision", "/synthetic/shot", body)


# ----------------------------------------------------------------------------- machine


@app.get("/api/machine/status")
async def machine_status(_device: str = Device) -> Any:
    return await core.proxy("GET", "machine", "/status")


@app.post("/api/machine/{action}")
async def machine_action(action: str, body: dict[str, Any] = Body(default_factory=dict), device: str = Device) -> Any:
    if action not in MACHINE_ACTIONS:
        raise HTTPException(status_code=404, detail=f"unknown machine action {action}")
    if action == "connect":
        body = {}  # tablets connect to the configured machine only; scanning is operator-only
    if action == "command":
        if body.get("action") not in TABLET_MACHINE_COMMANDS:
            raise HTTPException(status_code=400, detail="unsupported machine command")
    if action in ("arm", "disarm") or body.get("action") in ("start", "stop"):
        log.warning("tablet %s: machine %s %s", device, action, body.get("action", ""))
    return await core.proxy("POST", "machine", f"/{action}", body, timeout=30)


# ----------------------------------------------------------------------------- live events


def public_ui(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k != "pairing_pin"}  # tablets never need the PIN


async def broadcast(subject: str, data: dict[str, Any]) -> None:
    if not core.controller_clients:
        return
    if subject == "platform.ui.state":
        data = public_ui(data)
    await core.send_json(core.controller_clients.keys(), {"subject": subject, "data": data})


@app.websocket("/ws")
async def controller_ws(ws: WebSocket) -> None:
    host = ws.client.host if ws.client else ""
    header = ws.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else ws.query_params.get("token")
    try:
        device = _authorize(host, token)
    except HTTPException:
        await ws.close(code=4401)
        return
    await ws.accept()
    before = core.live_controllers()
    core.controller_clients[ws] = {"device": device, "last_seen": core.now()}
    await ws.send_text(json.dumps({"subject": "controller.hello", "data": bootstrap(device)}))
    if core.live_controllers() != before:
        await core.publish_ui_state()
    try:
        while True:
            await ws.receive_text()  # heartbeat ({"op": "hb"}) or anything else keeps it alive
            if ws in core.controller_clients:
                core.controller_clients[ws]["last_seen"] = core.now()
    except WebSocketDisconnect:
        pass
    finally:
        await drop_controller(ws, reason="closed")


async def drop_controller(ws: WebSocket, reason: str) -> None:
    info = core.controller_clients.pop(ws, None)
    if info is None:
        return
    log.info("controller %s gone (%s)", info["device"], reason)
    with contextlib.suppress(Exception):
        await ws.close()
    if core.live_controllers() == 0:
        machine = state["machine"] or {}
        if cfg.controller.stop_on_controller_loss and machine.get("running"):
            log.warning("last controller lost while feeding -> STOP")
            with contextlib.suppress(Exception):
                await svc.bus.request(
                    MachineCommand.SUBJECT, MachineCommand(action="stop", requested_by="gateway"), timeout=3.0
                )
    await core.publish_ui_state()


async def heartbeat_watchdog() -> None:
    timeout = cfg.controller.heartbeat_timeout_s
    while True:
        await asyncio.sleep(0.5)
        stale = [ws for ws, info in core.controller_clients.items() if core.now() - info["last_seen"] > timeout]
        for ws in stale:
            await drop_controller(ws, reason="heartbeat timeout")


# ----------------------------------------------------------------------------- server


class _EmbeddedServer(uvicorn.Server):
    """Second uvicorn server in the gateway process; the main server owns the signal handlers."""

    @contextlib.contextmanager
    def capture_signals(self):  # type: ignore[override]
        yield


server: _EmbeddedServer | None = None


async def serve() -> None:
    global server
    config = uvicorn.Config(app, host=cfg.controller.host, port=cfg.controller.port, log_level="warning", lifespan="off")
    server = _EmbeddedServer(config)
    log.info("tablet controller API on %s:%s  (install page %s)", cfg.controller.host, cfg.controller.port, core.controller_url())
    try:
        await server.serve()
    except SystemExit:  # uvicorn exits when it cannot bind; keep the operator side running
        log.error("tablet controller could not listen on port %s (in use?)", cfg.controller.port)
        svc.status = "degraded"
        svc.details["controller_error"] = f"port {cfg.controller.port} unavailable"


async def shutdown() -> None:
    if server is not None:
        server.should_exit = True
