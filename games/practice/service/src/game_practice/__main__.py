"""Practice Mode game service: ``python -m game_practice`` (started by the supervisor).

The player rallies with the PUSUN ball machine (driven from the tablet). For every real shot that
reaches the screen this service computes the virtual flight and landing and keeps the stats.

Listens:   vision.shot.handoff, session.control
Publishes: game.practice.shot   one per shot: speed, result, zone, landing, flight samples (court frame)
           game.practice.state  stats snapshot (on change and every 5 s)
REST:      GET /state, POST /reset (= POST /actions/reset, the tablet button),
           GET /demo-shot (launch parameters for a believable synthetic shot)
"""

from __future__ import annotations

import asyncio
import math
import os
import random
from typing import Any

from dropshot_platform.config import load_site_config
from dropshot_platform.events import GameState, SessionControl, ShotHandoff
from dropshot_platform.service import DropShotService

from .flight import Physics, RoomFrame, simulate, solve_elevation
from .rules import Rules

GAME_ID = os.environ.get("DROPSHOT_GAME_ID", "practice")
svc = DropShotService(f"game-{GAME_ID}", port=int(os.environ.get("DROPSHOT_PORT", "8801")))

room, _ = load_site_config("room")
physics_cfg = room.get("physics", {})
PHYSICS = Physics(
    gravity_mps2=float(physics_cfg.get("gravity_mps2", 9.81)),
    drag_k_per_m=float(physics_cfg.get("drag_k_per_m", 0.0)),
    ball_radius_m=float(room["tracking"]["ball_radius_m"]),
)
FRAME = RoomFrame.from_room_config(room)
PLAYER_X = float(room["room"]["player_nominal_m"][0]) - FRAME.screen_center_x_m
rules = Rules(frame=FRAME, physics=PHYSICS)
session: dict[str, Any] = {"id": None}


async def publish_state() -> None:
    snap = rules.snapshot()
    svc.details = {"shots": snap["shots"], "in_pct": snap["in_pct"]}
    await svc.bus.publish(GameState.subject_for(GAME_ID), GameState(game_id=GAME_ID, session_id=session["id"], state=snap))


@svc.on_startup
async def startup(bus) -> None:
    async def on_shot(shot: ShotHandoff, _msg) -> None:
        result = rules.on_handoff(shot.shot_id, shot.speed_kph, shot.screen_contact_m, shot.velocity_mps, shot.quality_flags)
        if result is None:
            return
        await bus.publish(
            f"game.{GAME_ID}.shot",
            result.event() | {"game_id": GAME_ID, "session_id": session["id"], "source": svc.name},
        )
        await publish_state()

    async def on_session(event: SessionControl, _msg) -> None:
        if event.game_id not in (None, GAME_ID):
            return
        if event.action == "start":
            rules.reset()
        session["id"] = event.session_id if event.action in ("start", "resume") else None
        await publish_state()

    async def periodic() -> None:
        while True:
            await asyncio.sleep(5.0)
            if rules.shots:
                await publish_state()  # balls/min decays even without new shots

    await bus.subscribe(ShotHandoff.SUBJECT, ShotHandoff, on_shot)
    await bus.subscribe(SessionControl.SUBJECT, SessionControl, on_session)
    svc.spawn(periodic())
    await publish_state()


@svc.app.get("/state")
async def state() -> dict[str, Any]:
    return rules.snapshot() | {"session_id": session["id"]}


@svc.app.post("/reset")
@svc.app.post("/actions/reset")  # the tablet's "Reset stats" button (game.yaml controller.actions)
async def reset() -> dict[str, Any]:
    rules.reset()
    await publish_state()
    return rules.snapshot()


@svc.app.get("/demo-shot")
async def demo_shot() -> dict[str, Any]:
    """Launch parameters for the synthetic camera source: mostly balls in, some net/long/wide."""
    return demo_parameters(random.Random())


def demo_parameters(rng: random.Random) -> dict[str, Any]:
    """Pick an outcome, aim for it, and check the aim with the same flight model (no spin yet, so
    flat balls cannot dip into the service box: some targets need a few tries)."""
    kind = rng.choices(["in", "long", "wide", "net"], weights=[70, 12, 10, 8])[0]
    params: dict[str, Any] = {}
    for _ in range(12):
        params = _aim(rng, kind)
        if _outcome(params) == kind:
            break
    return params


def _outcome(params: dict[str, Any]) -> str:
    speed = params["speed_kph"] / 3.6
    el, az = math.radians(params["elevation_deg"]), math.radians(params["azimuth_deg"])
    v = (speed * math.cos(el) * math.sin(az), speed * math.cos(el) * math.cos(az), speed * math.sin(el))
    return simulate((PLAYER_X, 0.4, 1.0), v, PHYSICS, rules.court).result


def _aim(rng: random.Random, kind: str) -> dict[str, Any]:
    court = rules.court
    half = court.singles_width_m / 2
    if kind == "in":
        tx, ty = rng.uniform(-half + 0.3, half - 0.3), rng.uniform(court.net_y + 1.5, court.length_m - 0.3)
    elif kind == "long":
        tx, ty = rng.uniform(-half + 0.5, half - 0.5), rng.uniform(court.length_m + 0.3, court.length_m + 2.5)
    elif kind == "wide":
        tx, ty = rng.choice([-1, 1]) * rng.uniform(half + 0.3, half + 1.5), rng.uniform(court.net_y + 3, court.length_m - 1)
    else:
        tx, ty = rng.uniform(-2.5, 2.5), rng.uniform(FRAME.baseline_y_m + 0.6, court.net_y - 0.2)
    start = (PLAYER_X, 0.4, 1.0)  # the synthetic source hits from 0.4 m inside the baseline, 1 m high
    dx, dy = tx - start[0], ty - start[1]
    distance = math.hypot(dx, dy)
    speed_kph = rng.uniform(75, 125)
    elevation = solve_elevation(speed_kph / 3.6, start[1] + distance, start, PHYSICS, court)
    if elevation is None:
        elevation = rng.uniform(3, 8)
    return {
        "speed_kph": round(speed_kph, 1),
        "azimuth_deg": round(math.degrees(math.atan2(dx, dy)), 2),
        "elevation_deg": elevation,
        "intent": kind,
    }


if __name__ == "__main__":
    svc.run()
