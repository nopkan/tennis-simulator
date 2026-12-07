"""__GAME_NAME__ game service: ``python -m __GAME_PY__`` (started by the supervisor).

Listens:  vision.shot.handoff, game.__GAME_ID__.result (from Unity), session.control
Publishes: game.__GAME_ID__.state  (Unity + dashboard)
REST:     GET /state, POST /reset, POST /feed (ask the ball machine for balls; needs arming)
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import HTTPException

from dropshot_platform.events import GameShotResult, GameState, MachineCommand, SessionControl, ShotHandoff
from dropshot_platform.games import discover_games
from dropshot_platform.service import DropShotService

from .rules import Rules

GAME_ID = os.environ.get("DROPSHOT_GAME_ID", "__GAME_ID__")
svc = DropShotService(f"game-{GAME_ID}", port=int(os.environ.get("DROPSHOT_PORT", "__GAME_PORT__")))
rules = Rules()
session: dict[str, Any] = {"id": None}


async def publish_state() -> None:
    snap = rules.snapshot()
    svc.details = {"shots": snap["shots"], "score": snap["score"]}
    await svc.bus.publish(
        GameState.subject_for(GAME_ID),
        GameState(game_id=GAME_ID, session_id=session["id"], state=snap),
    )


@svc.on_startup
async def startup(bus) -> None:
    async def on_shot(shot: ShotHandoff, _msg) -> None:
        if rules.on_shot(shot.shot_id, shot.speed_kph, shot.quality_flags):
            await publish_state()

    async def on_result(result: GameShotResult, _msg) -> None:
        if result.game_id == GAME_ID and rules.on_result(result.shot_id, result.result, result.score_delta):
            await publish_state()

    async def on_session(event: SessionControl, _msg) -> None:
        if event.action == "start":
            rules.reset()
        session["id"] = event.session_id if event.action in ("start", "resume") else None
        await publish_state()

    await bus.subscribe(ShotHandoff.SUBJECT, ShotHandoff, on_shot)
    await bus.subscribe(GameShotResult.subject_for(GAME_ID), GameShotResult, on_result)
    await bus.subscribe(SessionControl.SUBJECT, SessionControl, on_session)
    await publish_state()


@svc.app.get("/state")
async def state() -> dict[str, Any]:
    return rules.snapshot() | {"session_id": session["id"]}


@svc.app.post("/reset")
async def reset() -> dict[str, Any]:
    rules.reset()
    await publish_state()
    return rules.snapshot()


@svc.app.post("/feed")
async def feed() -> dict[str, Any]:
    """Example of a game asking for balls. The machine service enforces arming + game.yaml permission."""
    manifest = discover_games().get(GAME_ID)
    if manifest is None or not manifest.machine.may_request_feeds:
        raise HTTPException(status_code=403, detail="game.yaml machine.may_request_feeds is false")
    ack = await svc.bus.request(
        MachineCommand.SUBJECT, MachineCommand(action="start", requested_by=GAME_ID), timeout=3.0
    )
    if not ack.get("accepted"):
        raise HTTPException(status_code=409, detail=ack.get("reason"))
    return ack


if __name__ == "__main__":
    svc.run()
