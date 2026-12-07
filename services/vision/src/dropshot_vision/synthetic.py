"""Deterministic synthetic shots: player hit -> flight toward the screen -> contact.

Gravity + optional quadratic drag, integrated at the configured sample rate. Contact is
when the ball centre reaches one ball radius in front of the screen plane (Y = radius),
linearly interpolated between the bracketing samples. All output is labelled synthetic.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import numpy as np


@dataclass
class SyntheticConfig:
    sample_rate_hz: float = 200.0
    speed_kph_range: tuple[float, float] = (60.0, 140.0)
    azimuth_deg_range: tuple[float, float] = (-12.0, 12.0)
    elevation_deg_range: tuple[float, float] = (-2.0, 12.0)
    position_noise_m: float = 0.004
    gravity_mps2: float = 9.81
    drag_k_per_m: float = 0.0
    ball_radius_m: float = 0.0335
    hit_point_m: tuple[float, float, float] = (3.25, 9.6, 1.0)


@dataclass
class Sample:
    t_s: float
    position_m: tuple[float, float, float]
    velocity_mps: tuple[float, float, float]


@dataclass
class SyntheticShot:
    speed_kph: float
    azimuth_deg: float
    elevation_deg: float
    samples: list[Sample] = field(default_factory=list)
    contact_t_s: float | None = None
    contact_m: tuple[float, float, float] | None = None
    contact_velocity_mps: tuple[float, float, float] | None = None


def launch_velocity(speed_kph: float, azimuth_deg: float, elevation_deg: float) -> np.ndarray:
    """Azimuth = atan2(vx, -vy) (positive = to the right); elevation above horizontal."""
    speed = speed_kph / 3.6
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return np.array(
        [speed * math.cos(el) * math.sin(az), -speed * math.cos(el) * math.cos(az), speed * math.sin(el)]
    )


def simulate(
    cfg: SyntheticConfig,
    speed_kph: float | None = None,
    azimuth_deg: float | None = None,
    elevation_deg: float | None = None,
    seed: int | None = None,
    max_time_s: float = 3.0,
) -> SyntheticShot:
    rng = random.Random(seed)
    speed_kph = speed_kph if speed_kph is not None else rng.uniform(*cfg.speed_kph_range)
    azimuth_deg = azimuth_deg if azimuth_deg is not None else rng.uniform(*cfg.azimuth_deg_range)
    elevation_deg = elevation_deg if elevation_deg is not None else rng.uniform(*cfg.elevation_deg_range)

    dt = 1.0 / cfg.sample_rate_hz
    g = np.array([0.0, 0.0, -cfg.gravity_mps2])
    p = np.array(cfg.hit_point_m, dtype=float)
    v = launch_velocity(speed_kph, azimuth_deg, elevation_deg)
    shot = SyntheticShot(speed_kph, azimuth_deg, elevation_deg)

    t = 0.0
    prev_p, prev_v = p.copy(), v.copy()
    while t < max_time_s:
        noise = np.array([rng.gauss(0, cfg.position_noise_m) for _ in range(3)])
        shot.samples.append(Sample(t, tuple(p + noise), tuple(v)))
        prev_p, prev_v = p.copy(), v.copy()
        a = g - cfg.drag_k_per_m * np.linalg.norm(v) * v
        v = v + a * dt
        p = p + v * dt
        t += dt
        if p[2] <= cfg.ball_radius_m:  # hit the floor before the screen: no contact
            return shot
        if p[1] <= cfg.ball_radius_m:
            frac = (prev_p[1] - cfg.ball_radius_m) / (prev_p[1] - p[1])
            c = prev_p + frac * (p - prev_p)
            cv = prev_v + frac * (v - prev_v)
            shot.contact_t_s = t - dt + frac * dt
            shot.contact_m = (float(c[0]), 0.0, float(c[2]))  # projected onto the screen surface
            shot.contact_velocity_mps = (float(cv[0]), float(cv[1]), float(cv[2]))
            return shot
    return shot
