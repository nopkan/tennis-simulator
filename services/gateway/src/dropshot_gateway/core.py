"""Shared gateway state used by the operator app (127.0.0.1:8700) and the tablet controller API
(LAN :8780, used by the Android app): service health, active game/session, machine status, UI
language, paired tablets."""

from __future__ import annotations

import json
import socket
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx
from fastapi import HTTPException, WebSocket
from fastapi.responses import FileResponse

from dropshot_platform import i18n
from dropshot_platform.config import load_site_config, platform_config, repo_root
from dropshot_platform.events import UiState
from dropshot_platform.games import GameManifest, discover_games
from dropshot_platform.service import DropShotService

from .pairing import PairingStore

svc = DropShotService("gateway")
cfg = platform_config()
PACKAGE = Path(__file__).parent
STATIC = PACKAGE / "static"
SHARED_ART = repo_root() / "platform/unity/com.dropshot.art/Runtime/Resources/DropShot"
DATA = repo_root() / cfg.paths.data
# The Android controller app; scripts\build-controller-apk.ps1 puts the build here.
CONTROLLER_APK = DATA / "downloads" / "DropShotController.apk"
ANDROID_PACKAGE = "com.dropshot.controller"
CONTROLLER_API_VERSION = 1

health: dict[str, dict[str, Any]] = {}
recent: deque[dict[str, Any]] = deque(maxlen=150)
state: dict[str, Any] = {
    "active_game": None,
    "unity_package": None,
    "machine": None,
    "session_id": None,
    "pending_session_game": None,  # start a session once this game's service reports healthy
}
unity_clients: set[WebSocket] = set()
track_clients: set[WebSocket] = set()
controller_clients: dict[WebSocket, dict[str, Any]] = {}  # ws -> {"device": id, "last_seen": monotonic}

pairing = PairingStore(DATA / "controller-devices.json", pin_ttl_s=cfg.controller.pin_ttl_s)

MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",   # explicit: Windows' registry may map .js to text/plain
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
ART_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".svg"}


# ----------------------------------------------------------------------------- helpers


def service_url(name: str) -> str:
    return f"http://{cfg.host}:{cfg.services[name].port}"


async def proxy(method: str, base_url: str, path: str, body: Any = None, timeout: float = 15.0) -> Any:
    """Forward a request to a local service (``base_url`` is a service name or an http URL)."""
    url = (base_url if base_url.startswith("http") else service_url(base_url)) + path
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(method, url, json=body)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"{base_url} unreachable: {exc}") from exc
    if resp.status_code >= 400:
        is_json = resp.headers.get("content-type", "").startswith("application/json")
        detail = resp.json().get("detail") if is_json else resp.text
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp.json()


def file_response(base: Path, relative: str, allowed: set[str], no_cache: bool = True) -> FileResponse:
    """Serve ``base/relative`` if it stays inside ``base`` and has an allowed type, else 404."""
    root = base.resolve()
    target = (base / relative).resolve()
    if root not in target.parents or target.suffix.lower() not in allowed or not target.is_file():
        raise HTTPException(status_code=404, detail="not found")
    headers = {"Cache-Control": "no-cache"} if no_cache else None
    return FileResponse(target, media_type=MEDIA_TYPES.get(target.suffix.lower()), headers=headers)


def room_info() -> dict[str, Any]:
    """Room geometry Unity needs for RoomSpace / ScreenProjection (sent in platform.hello)."""
    room, is_example = load_site_config("room")
    r, s = room["room"], room["room"]["screen"]
    return {
        "screen_center_x_m": s["active_left_x_m"] + s["active_width_m"] / 2,
        "screen_left_x_m": s["active_left_x_m"],
        "screen_width_m": s["active_width_m"],
        "screen_bottom_z_m": s["active_bottom_z_m"],
        "screen_height_m": s["active_height_m"],
        "baseline_y_m": r["baseline_y_m"],
        "player_x_m": r["player_nominal_m"][0],
        "eye_height_m": r.get("player_eye_height_m", 1.6),
        "gravity_mps2": room.get("physics", {}).get("gravity_mps2", 9.81),
        "drag_k_per_m": room.get("physics", {}).get("drag_k_per_m", 0.0),  # same flight model as game services
        "is_example": is_example,
    }


def lan_ip() -> str:
    """Best guess of this PC's LAN address (what the tablet should open)."""
    if cfg.controller.advertise_host:
        return cfg.controller.advertise_host
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))  # UDP connect sends nothing; it just picks a route
            address = sock.getsockname()[0]
            if not address.startswith("127."):
                return address
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def controller_url() -> str:
    return f"http://{lan_ip()}:{cfg.controller.port}/"


def vision_is_synthetic() -> bool:
    details = (health.get("vision") or {}).get("details", {})
    return details.get("source", "synthetic") == "synthetic"


def live_controllers() -> int:
    return len(controller_clients)


# ----------------------------------------------------------------------------- UI language

_UI_FILE = DATA / "ui-state.json"


def _load_language() -> str:
    try:
        language = json.loads(_UI_FILE.read_text(encoding="utf-8")).get("language")
    except (OSError, ValueError):
        language = None
    return language if language in i18n.languages() else i18n.default_language()


ui: dict[str, Any] = {"language": _load_language()}


def set_language(language: str) -> None:
    if language not in i18n.languages():
        raise HTTPException(status_code=400, detail=f"language must be one of {i18n.languages()}")
    ui["language"] = language
    DATA.mkdir(parents=True, exist_ok=True)
    _UI_FILE.write_text(json.dumps({"language": language}), encoding="utf-8")


def ui_state(include_pin: bool) -> UiState:
    pin = pairing.current_pin() if (include_pin and cfg.controller.enabled and cfg.controller.pairing) else None
    return UiState(
        language=ui["language"],
        languages=i18n.languages(),
        controllers_connected=live_controllers(),
        controller_url=controller_url() if cfg.controller.enabled else None,
        pairing_pin=pin,
        source="gateway",
    )


async def publish_ui_state() -> None:
    """Projector + dashboards learn about language / controller changes through the bus."""
    if svc.bus.connected:
        await svc.bus.publish_event(ui_state(include_pin=True))


# ----------------------------------------------------------------------------- games for players


def player_games() -> list[dict[str, Any]]:
    games = []
    for m in sorted(discover_games().values(), key=lambda g: (g.order, g.id)):
        if not m.listed:
            continue
        games.append(
            {
                "id": m.id,
                "name": m.name,  # fallback; players see i18n game.<id>.name
                "version": m.version,
                "order": m.order,
                "tile": f"/art/games/{m.id}/Tile.png" if (m.art_dir / "Tile.png").is_file() else None,
                "active": m.id == state["active_game"],
                "controls": controls_of(m),
            }
        )
    return games


def controls_of(manifest: GameManifest) -> dict[str, Any]:
    """What the Android controller shows while this game is active (game.yaml ``controller:``)."""
    spec = manifest.controller
    return {
        "machine_panel": spec.machine_panel,
        "demo_shot": spec.demo_shot,
        "actions": [
            {"id": a.id, "label_key": f"game.{manifest.id}.{a.label_key}", "confirm": a.confirm} for a in spec.actions
        ],
    }


def game_url(game_id: str) -> str:
    manifest = discover_games().get(game_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail=f"unknown game {game_id}")
    return f"http://{cfg.host}:{manifest.service.port}"


async def send_json(clients, message: dict[str, Any]) -> None:
    text = json.dumps(message, separators=(",", ":"))
    for ws in list(clients):
        try:
            await ws.send_text(text)
        except Exception:  # noqa: BLE001 - dead socket; its own loop cleans up
            pass


def now() -> float:
    return time.monotonic()
