import math

from dropshot_vision.screen import ScreenArea
from dropshot_vision.synthetic import SyntheticConfig, launch_velocity, simulate


def test_launch_velocity_signs():
    v = launch_velocity(108.0, 10.0, 5.0)
    assert v[1] < 0, "outgoing shots move toward the screen (vy < 0)"
    assert v[0] > 0, "positive azimuth goes right"
    assert v[2] > 0
    assert math.isclose(float((v**2).sum()) ** 0.5, 30.0, rel_tol=1e-9)
    assert math.isclose(math.degrees(math.atan2(v[0], -v[1])), 10.0, rel_tol=1e-9)


def test_straight_shot_reaches_screen_deterministically():
    cfg = SyntheticConfig(position_noise_m=0.0)
    shot = simulate(cfg, speed_kph=108, azimuth_deg=0, elevation_deg=4, seed=1)
    assert shot.contact_m is not None
    x, y, z = shot.contact_m
    assert y == 0.0 and math.isclose(x, cfg.hit_point_m[0], abs_tol=1e-9)
    # ~9.6 m at ~30 m/s -> ~0.32 s of flight
    assert 0.25 < shot.contact_t_s < 0.4
    again = simulate(cfg, speed_kph=108, azimuth_deg=0, elevation_deg=4, seed=1)
    assert again.contact_m == shot.contact_m


def test_downward_shot_hits_floor_first():
    shot = simulate(SyntheticConfig(position_noise_m=0.0), speed_kph=40, azimuth_deg=0, elevation_deg=-20)
    assert shot.contact_m is None


def test_screen_uv_origin_top_left():
    s = ScreenArea(0.25, 6.0, 0.3, 3.4)
    u0, v0 = s.uv(0.25, 3.7)
    assert math.isclose(u0, 0.0, abs_tol=1e-12) and math.isclose(v0, 0.0, abs_tol=1e-12)
    u, v = s.uv(6.25, 0.3)
    assert math.isclose(u, 1.0) and math.isclose(v, 1.0)
    assert not s.contains(7.0, 1.0)
