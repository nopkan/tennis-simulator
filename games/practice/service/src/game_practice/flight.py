"""Virtual flight of a real shot after it reaches the screen. Pure functions, no I/O.

Same model as Unity's ``BallFlight`` (gravity + quadratic drag, semi-implicit Euler, thin net
plane, first bounce at z = ball radius), so the tablet, the projector and the stats agree.

Court frame (metres), used everywhere in this game:
    x  across the court from the centre line, positive to the player's right
    y  along the court from the NEAR baseline (where the real player stands) towards the far one
    z  height above the floor
RoomXYZ -> court:  x = X - screen_center_x,  y = baseline_y - Y,  z = Z   (velocity: vx, -vY, vZ)
The screen plane (Y = 0) is at court y = baseline_y (about 10 m), i.e. just before the net.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

Result = Literal["in", "net", "long", "wide"]
Zone = Literal["service", "mid", "deep"]


@dataclass(frozen=True)
class Court:
    length_m: float = 23.77
    singles_width_m: float = 8.23
    net_height_m: float = 0.914        # centre height; constant across, like Unity's net plane
    service_line_from_net_m: float = 6.40
    deep_zone_m: float = 2.74          # last part of the backcourt counted as "deep"

    @property
    def net_y(self) -> float:
        return self.length_m / 2

    @property
    def service_line_y(self) -> float:
        return self.net_y + self.service_line_from_net_m


@dataclass(frozen=True)
class Physics:
    gravity_mps2: float = 9.81
    drag_k_per_m: float = 0.0          # placeholder until fitted from recorded flights
    ball_radius_m: float = 0.0335


@dataclass(frozen=True)
class RoomFrame:
    screen_center_x_m: float = 3.25
    baseline_y_m: float = 10.0

    def point(self, room_xyz: list[float] | tuple[float, ...]) -> tuple[float, float, float]:
        x, y, z = room_xyz[:3]
        return (x - self.screen_center_x_m, self.baseline_y_m - y, z)

    def velocity(self, room_v: list[float] | tuple[float, ...]) -> tuple[float, float, float]:
        vx, vy, vz = room_v[:3]
        return (vx, -vy, vz)

    @classmethod
    def from_room_config(cls, room: dict[str, Any]) -> RoomFrame:
        r, s = room["room"], room["room"]["screen"]
        return cls(screen_center_x_m=s["active_left_x_m"] + s["active_width_m"] / 2, baseline_y_m=r["baseline_y_m"])


@dataclass
class Flight:
    result: Result
    landing: tuple[float, float]                 # court x, y of the first bounce (or net contact)
    flight_time_s: float                          # from the screen to the bounce / net
    net_clearance_m: float | None                 # ball bottom above the net tape; None if it never got there
    zone: Zone | None                             # only for balls that land in
    samples: list[tuple[float, float, float, float]] = field(default_factory=list)  # t, x, y, z

    @property
    def is_in(self) -> bool:
        return self.result == "in"


def classify(x: float, y: float, court: Court = Court()) -> Result:
    if y < court.net_y:
        return "net"  # came down on the player's side of the net
    if y > court.length_m:
        return "long"
    if abs(x) > court.singles_width_m / 2:
        return "wide"
    return "in"


def zone_of(y: float, court: Court = Court()) -> Zone:
    if y <= court.service_line_y:
        return "service"
    if y >= court.length_m - court.deep_zone_m:
        return "deep"
    return "mid"


def simulate(
    start: tuple[float, float, float],
    velocity: tuple[float, float, float],
    physics: Physics = Physics(),
    court: Court = Court(),
    dt: float = 0.002,
    sample_every_s: float = 0.02,
    max_time_s: float = 5.0,
) -> Flight:
    """Fly the ball from ``start`` (court frame) until the first bounce or the net."""
    x, y, z = start
    vx, vy, vz = velocity
    g, k, r = physics.gravity_mps2, physics.drag_k_per_m, physics.ball_radius_m
    t = 0.0
    next_sample = 0.0
    samples: list[tuple[float, float, float, float]] = []
    clearance: float | None = None

    def done(result: Result, lx: float, ly: float, lz: float, lt: float) -> Flight:
        samples.append((round(lt, 4), round(lx, 4), round(ly, 4), round(lz, 4)))
        zone = zone_of(ly, court) if result == "in" else None
        return Flight(result, (round(lx, 3), round(ly, 3)), round(lt, 4), clearance, zone, samples)

    while t < max_time_s:
        if t >= next_sample:
            samples.append((round(t, 4), round(x, 4), round(y, 4), round(z, 4)))
            next_sample += sample_every_s
        speed = math.sqrt(vx * vx + vy * vy + vz * vz)
        vx -= k * speed * vx * dt
        vy -= k * speed * vy * dt
        vz -= (g + k * speed * vz) * dt
        nx, ny, nz = x + vx * dt, y + vy * dt, z + vz * dt

        if y < court.net_y <= ny:  # swept test against the thin net plane
            f = (court.net_y - y) / (ny - y)
            cx, cz = x + (nx - x) * f, z + (nz - z) * f
            clearance = round(cz - r - court.net_height_m, 3)
            if cz < court.net_height_m + r:
                return done("net", cx, court.net_y, cz, t + dt * f)

        if nz < r and vz < 0:
            f = (z - r) / max(1e-9, z - nz)
            f = min(max(f, 0.0), 1.0)
            lx, ly = x + (nx - x) * f, y + (ny - y) * f
            return done(classify(lx, ly, court), lx, ly, r, t + dt * f)

        x, y, z = nx, ny, nz
        t += dt

    return done(classify(x, y, court), x, y, z, t)  # pathological input (e.g. ball going up forever)


def solve_elevation(
    speed_mps: float,
    target_y: float,
    start: tuple[float, float, float],
    physics: Physics = Physics(),
    court: Court = Court(),
    lo_deg: float = -5.0,
    hi_deg: float = 25.0,
) -> float | None:
    """Launch elevation (degrees, straight down the court) whose flight bounces at ``target_y``.
    Bisection on the low trajectory. Used for demo shots; None if unreachable."""

    def landing_y(elevation_deg: float) -> float:
        el = math.radians(elevation_deg)
        v = (0.0, speed_mps * math.cos(el), speed_mps * math.sin(el))
        flight = simulate(start, v, physics, Court(net_height_m=0.0, length_m=court.length_m), sample_every_s=10.0)
        return flight.landing[1]

    a, b = lo_deg, hi_deg
    if not landing_y(a) <= target_y <= landing_y(b):
        return None
    for _ in range(40):
        mid = (a + b) / 2
        if landing_y(mid) < target_y:
            a = mid
        else:
            b = mid
    return round((a + b) / 2, 3)
