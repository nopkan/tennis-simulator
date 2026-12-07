import math
import random

import pytest

from game_practice.flight import Court, Physics, RoomFrame, classify, simulate, solve_elevation, zone_of
from game_practice.rules import Rules

COURT = Court()


def launch(speed_kph: float, elevation_deg: float, azimuth_deg: float = 0.0):
    v = speed_kph / 3.6
    el, az = math.radians(elevation_deg), math.radians(azimuth_deg)
    return (v * math.cos(el) * math.sin(az), v * math.cos(el) * math.cos(az), v * math.sin(el))


# ----------------------------------------------------------------------------- flight


def test_classify_regions():
    assert classify(0, 15) == "in"
    assert classify(4.0, COURT.length_m) == "in"          # lines are in
    assert classify(0, COURT.length_m + 0.01) == "long"
    assert classify(4.2, 15) == "wide"
    assert classify(0, 11.0) == "net"                      # bounced on the player's side


def test_zones():
    assert zone_of(COURT.net_y + 1) == "service"
    assert zone_of(COURT.service_line_y + 1) == "mid"
    assert zone_of(COURT.length_m - 1) == "deep"


# Shots start at the screen (court y = 10), only ~14 m from the far baseline, so a ball that lands
# in is usually already travelling slightly downwards there.


def test_vacuum_flight_matches_closed_form():
    start, v = (0.0, 10.0, 1.2), launch(90, -2)
    flight = simulate(start, v, Physics(drag_k_per_m=0.0), dt=0.0005)
    vy, vz = v[1], v[2]
    r = Physics().ball_radius_m
    t = (vz + math.sqrt(vz * vz + 2 * 9.81 * (1.2 - r))) / 9.81
    assert flight.result == "in"
    assert flight.flight_time_s == pytest.approx(t, abs=0.003)
    assert flight.landing[1] == pytest.approx(10.0 + vy * t, abs=0.03)
    assert flight.zone is not None
    assert flight.samples[0][1:] == pytest.approx(start)
    assert flight.samples[-1][3] == pytest.approx(r, abs=1e-6)


def test_low_ball_hits_the_net():
    flight = simulate((0.0, 10.0, 0.5), launch(80, -2), Physics())
    assert flight.result == "net"
    assert flight.landing[1] == pytest.approx(COURT.net_y)
    assert flight.net_clearance_m is not None and flight.net_clearance_m < 0
    assert flight.zone is None


def test_net_clearance_reported_for_balls_over_the_net():
    flight = simulate((0.0, 10.0, 1.5), launch(100, 3), Physics())
    assert flight.net_clearance_m is not None and flight.net_clearance_m > 0


def test_fast_high_ball_is_long_and_angled_ball_is_wide():
    assert simulate((0.0, 10.0, 1.5), launch(140, 10), Physics()).result == "long"
    assert simulate((0.0, 10.0, 1.2), launch(90, -2, azimuth_deg=25), Physics()).result == "wide"


def test_drag_shortens_the_flight():
    start, v = (0.0, 10.0, 1.2), launch(120, 6)
    vacuum = simulate(start, v, Physics(drag_k_per_m=0.0))
    air = simulate(start, v, Physics(drag_k_per_m=0.02))
    assert air.landing[1] < vacuum.landing[1]


def test_room_frame_conversion():
    frame = RoomFrame(screen_center_x_m=3.25, baseline_y_m=10.0)
    assert frame.point([3.25, 0.0, 1.0]) == (0.0, 10.0, 1.0)   # screen centre is court y = 10
    assert frame.point([4.25, 10.0, 0.0]) == (1.0, 0.0, 0.0)   # player's baseline
    assert frame.velocity([1.0, -30.0, 2.0]) == (1.0, 30.0, 2.0)


def test_solve_elevation_hits_target():
    start = (0.0, 0.4, 1.0)
    for target in (15.0, 20.0, 23.0):
        el = solve_elevation(100 / 3.6, target, start)
        assert el is not None
        flight = simulate(start, launch(100, el), Physics(), Court(net_height_m=0.0))
        assert flight.landing[1] == pytest.approx(target, abs=0.05)
    assert solve_elevation(20 / 3.6, 23.0, start) is None  # too slow to get there on a low ball


# ----------------------------------------------------------------------------- rules


def handoff(rules: Rules, shot_id: str, speed_kph: float, elevation_deg: float, azimuth_deg: float = 0.0):
    # screen contact at the centre, 1.2 m high; RoomXYZ velocity points towards the screen (-Y)
    vx, vy, vz = launch(speed_kph, elevation_deg, azimuth_deg)
    return rules.on_handoff(shot_id, speed_kph, [3.25, 0.0, 1.2], [vx, -vy, vz], [])


def test_duplicates_are_ignored():
    rules = Rules()
    assert handoff(rules, "s1", 100, 5) is not None
    assert handoff(rules, "s1", 100, 5) is None
    assert rules.snapshot()["shots"] == 1


def test_stats():
    clock = [1000.0]
    rules = Rules(clock=lambda: clock[0])
    handoff(rules, "a", 90, -2)       # in
    handoff(rules, "b", 110, -3)      # in
    handoff(rules, "c", 140, 12)      # long
    handoff(rules, "d", 80, -12)      # net
    snap = rules.snapshot()
    assert snap["shots"] == 4
    assert snap["in"] == 2 and snap["out"] == 1 and snap["net"] == 1
    assert snap["in_pct"] == 50.0
    assert snap["avg_speed_kph"] == 105.0 and snap["max_speed_kph"] == 140.0
    assert snap["best_streak"] == 2 and snap["streak"] == 0
    assert len(snap["landings"]) == 4 and snap["landings"][0]["result"] == "in"
    assert sum(snap["speed_histogram"]["counts"]) == 4
    assert snap["last_shot"]["result"] == "net"
    assert snap["balls_per_min"] == 4
    clock[0] += 61
    assert rules.snapshot()["balls_per_min"] == 0


def test_shot_event_has_samples_for_animation():
    rules = Rules()
    shot = handoff(rules, "s", 100, 5)
    event = shot.event()
    assert event["samples"][0][0] == 0.0
    assert len(event["samples"]) > 10
    assert event["landing_m"] == list(shot.flight.landing)


def test_reset_keeps_configuration():
    frame = RoomFrame(screen_center_x_m=4.0, baseline_y_m=9.0)
    rules = Rules(frame=frame)
    handoff(rules, "s", 100, 5)
    rules.reset()
    assert rules.shots == 0 and rules.last is None and rules.frame is frame
    assert handoff(rules, "s", 100, 5) is not None  # dedupe memory is cleared too


def test_demo_shots_mostly_do_what_they_intend():
    from game_practice.__main__ import FRAME, PHYSICS, PLAYER_X, demo_parameters

    rng = random.Random(7)
    intents, agree = [], 0
    for _ in range(60):
        p = demo_parameters(rng)
        v = launch(p["speed_kph"], p["elevation_deg"], p["azimuth_deg"])
        agree += simulate((PLAYER_X, 0.4, 1.0), v, PHYSICS).result == p["intent"]
        intents.append(p["intent"])
    assert agree >= 57
    assert intents.count("in") > 30 and len(set(intents)) == 4
    assert FRAME.baseline_y_m > 0
