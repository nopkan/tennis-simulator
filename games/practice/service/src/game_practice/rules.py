"""Practice Mode rules and statistics. Pure (no I/O): the service feeds shots in and publishes
what comes out, so everything here is unit-tested."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from .flight import Court, Flight, Physics, RoomFrame, simulate

LANDINGS_KEPT = 60
SPEED_BIN_KPH = 10
SPEED_BINS = (40, 200)  # histogram range; slower/faster shots go to the first/last bin


@dataclass
class PracticeShot:
    shot_id: str
    speed_kph: float
    flight: Flight
    flags: list[str]
    t_wall: float

    def summary(self) -> dict[str, Any]:
        return {
            "shot_id": self.shot_id,
            "speed_kph": round(self.speed_kph, 1),
            "result": self.flight.result,
            "zone": self.flight.zone,
            "landing_m": list(self.flight.landing),
            "net_clearance_m": self.flight.net_clearance_m,
            "flight_time_s": self.flight.flight_time_s,
            "flags": self.flags,
        }

    def event(self) -> dict[str, Any]:
        """game.practice.shot: everything needed to animate the shot (court frame, see flight.py)."""
        return self.summary() | {"samples": self.flight.samples}


@dataclass
class Rules:
    frame: RoomFrame = field(default_factory=RoomFrame)
    physics: Physics = field(default_factory=Physics)
    court: Court = field(default_factory=Court)
    clock: Callable[[], float] = time.time

    shots: int = 0
    counts: dict[str, int] = field(default_factory=lambda: {"in": 0, "net": 0, "long": 0, "wide": 0})
    zones: dict[str, int] = field(default_factory=lambda: {"service": 0, "mid": 0, "deep": 0})
    speed_sum: float = 0.0
    max_speed_kph: float | None = None
    streak: int = 0
    best_streak: int = 0
    started_wall: float | None = None
    last: PracticeShot | None = None
    landings: deque = field(default_factory=lambda: deque(maxlen=LANDINGS_KEPT))
    recent_times: deque = field(default_factory=lambda: deque(maxlen=200))
    histogram: list[int] = field(default_factory=lambda: [0] * ((SPEED_BINS[1] - SPEED_BINS[0]) // SPEED_BIN_KPH))
    _seen: set[str] = field(default_factory=set)

    def reset(self) -> None:
        keep = (self.frame, self.physics, self.court, self.clock)
        self.__init__(*keep)  # type: ignore[misc]

    # ------------------------------------------------------------------ shots

    def on_handoff(
        self,
        shot_id: str,
        speed_kph: float,
        contact_room_m: list[float],
        velocity_room_mps: list[float],
        flags: list[str] | None = None,
    ) -> PracticeShot | None:
        """A real shot reached the screen. Returns None for duplicates (NATS may redeliver)."""
        if shot_id in self._seen:
            return None
        self._seen.add(shot_id)
        start = self.frame.point(contact_room_m)
        velocity = self.frame.velocity(velocity_room_mps)
        flight = simulate(start, velocity, self.physics, self.court)
        now = self.clock()
        shot = PracticeShot(shot_id, float(speed_kph), flight, list(flags or []), now)
        self._record(shot)
        return shot

    def _record(self, shot: PracticeShot) -> None:
        if self.started_wall is None:
            self.started_wall = shot.t_wall
        self.shots += 1
        self.counts[shot.flight.result] += 1
        if shot.flight.zone:
            self.zones[shot.flight.zone] += 1
        self.speed_sum += shot.speed_kph
        self.max_speed_kph = max(self.max_speed_kph or 0.0, shot.speed_kph)
        self.streak = self.streak + 1 if shot.flight.is_in else 0
        self.best_streak = max(self.best_streak, self.streak)
        self.landings.append(
            {
                "x": shot.flight.landing[0],
                "y": shot.flight.landing[1],
                "result": shot.flight.result,
                "speed_kph": round(shot.speed_kph, 1),
            }
        )
        self.recent_times.append(shot.t_wall)
        low, high = SPEED_BINS
        index = int((min(max(shot.speed_kph, low), high - 0.001) - low) // SPEED_BIN_KPH)
        self.histogram[index] += 1
        self.last = shot

    # ------------------------------------------------------------------ stats

    def balls_per_minute(self) -> float:
        now = self.clock()
        return float(sum(1 for t in self.recent_times if now - t <= 60.0))

    def snapshot(self) -> dict[str, Any]:
        out = self.counts["long"] + self.counts["wide"]
        return {
            "shots": self.shots,
            "in": self.counts["in"],
            "net": self.counts["net"],
            "out": out,
            "results": dict(self.counts),
            "zones": dict(self.zones),
            "in_pct": round(100.0 * self.counts["in"] / self.shots, 1) if self.shots else None,
            "avg_speed_kph": round(self.speed_sum / self.shots, 1) if self.shots else None,
            "max_speed_kph": round(self.max_speed_kph, 1) if self.max_speed_kph is not None else None,
            "streak": self.streak,
            "best_streak": self.best_streak,
            "balls_per_min": self.balls_per_minute(),
            "landings": list(self.landings),
            "speed_histogram": {"start_kph": SPEED_BINS[0], "bin_kph": SPEED_BIN_KPH, "counts": list(self.histogram)},
            "last_shot": self.last.summary() if self.last else None,
            "court": {
                "length_m": self.court.length_m,
                "singles_width_m": self.court.singles_width_m,
                "net_y_m": self.court.net_y,
                "service_line_y_m": self.court.service_line_y,
                "screen_y_m": self.frame.baseline_y_m,
            },
        }
