"""Vision service entry point: ``python -m dropshot_vision``.

Sources (config/cameras*.yaml ``camera_system.source``):
- synthetic : working now. ``POST /synthetic/shot`` or auto loop -> track.update + shot.handoff
- replay    : TODO Milestone 1 (recorded sessions under data/recordings)
- hikrobot  : TODO Milestone 2 (MVS SDK adapter). Reports ``degraded`` until implemented.
"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from fastapi import Body, HTTPException

from dropshot_platform.config import load_site_config
from dropshot_platform.events import SessionControl, ShotHandoff, TrackUpdate, monotonic_ns, new_id
from dropshot_platform.service import DropShotService

from .screen import ScreenArea
from .synthetic import SyntheticConfig, simulate

svc = DropShotService("vision")
room, room_is_example = load_site_config("room")
cams, cams_is_example = load_site_config("cameras")
source = cams["camera_system"]["source"]
syn_raw = cams.get("synthetic", {})
screen = ScreenArea.from_room(room)
syn_cfg = SyntheticConfig(
    sample_rate_hz=float(syn_raw.get("sample_rate_hz", 200)),
    speed_kph_range=tuple(syn_raw.get("speed_kph_range", (60, 140))),
    azimuth_deg_range=tuple(syn_raw.get("azimuth_deg_range", (-12, 12))),
    elevation_deg_range=tuple(syn_raw.get("elevation_deg_range", (-2, 12))),
    position_noise_m=float(syn_raw.get("position_noise_m", 0.004)),
    gravity_mps2=float(room.get("physics", {}).get("gravity_mps2", 9.81)),
    drag_k_per_m=float(room.get("physics", {}).get("drag_k_per_m", 0.0)),
    ball_radius_m=float(room["tracking"]["ball_radius_m"]),
    hit_point_m=(room["room"]["player_nominal_m"][0], room["room"]["baseline_y_m"] - 0.4, 1.0),
)
CALIBRATION_ID = "synthetic-uncalibrated"
state: dict[str, Any] = {"session_id": None, "shots": 0, "busy": False}


async def emit_synthetic_shot(**params: Any) -> dict[str, Any]:
    if state["busy"]:
        raise HTTPException(status_code=409, detail="a synthetic shot is already in flight")
    state["busy"] = True
    try:
        shot = simulate(syn_cfg, **params)
        track_id = new_id("track-")
        dt = 1.0 / syn_cfg.sample_rate_hz
        t0 = monotonic_ns()
        for seq, sample in enumerate(shot.samples):
            await svc.bus.publish_event(
                TrackUpdate(
                    session_id=state["session_id"],
                    track_id=track_id,
                    sequence=seq,
                    capture_monotonic_ns=t0 + int(sample.t_s * 1e9),
                    calibration_id=CALIBRATION_ID,
                    position_m=sample.position_m,
                    velocity_mps=sample.velocity_mps,
                    camera_ids=["synthetic"],
                    confidence=1.0,
                    measurement_kind="synthetic",
                )
            )
            await asyncio.sleep(dt)
        result: dict[str, Any] = {
            "speed_kph": round(shot.speed_kph, 1),
            "azimuth_deg": round(shot.azimuth_deg, 2),
            "elevation_deg": round(shot.elevation_deg, 2),
            "samples": len(shot.samples),
        }
        if shot.contact_m is None or shot.contact_velocity_mps is None or shot.contact_t_s is None:
            result["handoff"] = None
            return result
        x, _, z = shot.contact_m
        flags = ["synthetic"] + ([] if screen.contains(x, z) else ["outside_screen"])
        vx, vy, vz = shot.contact_velocity_mps
        handoff = ShotHandoff(
            session_id=state["session_id"],
            shot_id=new_id("shot-"),
            track_id=track_id,
            impact_monotonic_ns=t0 + int(shot.contact_t_s * 1e9),
            calibration_id=CALIBRATION_ID,
            screen_contact_m=shot.contact_m,
            screen_uv=screen.uv(x, z),
            velocity_mps=shot.contact_velocity_mps,
            speed_kph=round(3.6 * math.sqrt(vx * vx + vy * vy + vz * vz), 2),
            impact_kind="synthetic",
            confidence=1.0,
            quality_flags=flags,
        )
        await svc.bus.publish_event(handoff)
        state["shots"] += 1
        svc.details["synthetic_shots"] = state["shots"]
        result["handoff"] = handoff.model_dump()
        return result
    finally:
        state["busy"] = False


@svc.on_startup
async def startup(bus) -> None:
    svc.details = {"source": source, "room_config": "example" if room_is_example else "site"}
    if source != "synthetic":
        svc.status = "degraded"
        svc.details["note"] = f"source '{source}' not implemented yet; use synthetic"

    async def on_session(event: SessionControl, _msg) -> None:
        state["session_id"] = event.session_id if event.action in ("start", "resume") else None

    await bus.subscribe(SessionControl.SUBJECT, SessionControl, on_session)

    interval = float(syn_raw.get("auto_shot_interval_s", 0) or 0)
    if source == "synthetic" and interval > 0:

        async def auto_loop() -> None:
            while True:
                await asyncio.sleep(interval)
                if not state["busy"]:
                    await emit_synthetic_shot()

        svc.spawn(auto_loop())


@svc.app.post("/synthetic/shot")
async def synthetic_shot(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    if source != "synthetic":
        raise HTTPException(status_code=400, detail="vision source is not synthetic")
    allowed = {"speed_kph", "azimuth_deg", "elevation_deg", "seed"}
    params = {k: v for k, v in body.items() if k in allowed}
    return await emit_synthetic_shot(**params)


if __name__ == "__main__":
    svc.run()
