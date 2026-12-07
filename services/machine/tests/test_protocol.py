"""Frames must match the bytes the vendor app sends (see docs/pusun-ble-protocol.md)."""

import pytest

from dropshot_machine import protocol as p


def hx(s: str) -> bytes:
    return bytes.fromhex(s)


def test_frequency_matches_vendor_app():
    # vendor: {-86, 97, frequentNums[i], 0,0,0,0,0, frequentNums[i]^97, -91}, level 7 -> 33
    assert p.set_frequency(7) == hx("AA 61 21 00 00 00 00 00 40 A5")
    assert p.set_frequency(1) == bytes([0xAA, 0x61, 88, 0, 0, 0, 0, 0, 88 ^ 0x61, 0xA5])


def test_speed_matches_vendor_app():
    assert p.set_speed(13) == bytes([0xAA, 0x63, 105, 0, 0, 0, 0, 0, 105 ^ 0x63, 0xA5])


def test_spin_matches_vendor_app():
    assert p.set_spin(0) == hx("AA 62 00 00 00 00 00 00 62 A5")
    # positive: {-86, 98, 1, i*5, 0,0,0,0, (i*5)^99, -91}
    assert p.set_spin(3) == bytes([0xAA, 0x62, 1, 15, 0, 0, 0, 0, 15 ^ 99, 0xA5])
    # negative: {-86, 98, 2, -i*5, 0,0,0,0, (-i*5)^96, -91}
    assert p.set_spin(-2) == bytes([0xAA, 0x62, 2, 10, 0, 0, 0, 0, 10 ^ 96, 0xA5])


def test_aim_apply_stop_start_match_vendor_app():
    # {-86, 108, lr>>8, lr, ud>>8, ud, 0, 0, 1, -91}
    assert p.aim(2370, 1600) == bytes([0xAA, 0x6C, 0x09, 0x42, 0x06, 0x40, 0, 0, 0x01, 0xA5])
    assert p.apply_settings() == hx("AA 66 00 00 00 00 00 00 67 A5")
    assert p.query_power() == hx("AA 67 00 00 00 00 00 00 67 A5")
    assert p.stop() == hx("AA 6B 00 00 00 00 00 00 6B A5")
    # {-86, 106, 6|8, 0, 0, 0, 0, 0, 111, -91}
    assert p.start_feed(6) == hx("AA 6A 06 00 00 00 00 00 6F A5")
    assert p.start_feed(8) == hx("AA 6A 08 00 00 00 00 00 6F A5")


def test_start_variant_from_ble_name():
    # vendor: Integer.valueOf(name.trim().substring(3, 9)) < 650101 ? 6 : 8
    assert p.start_variant_for_name("PA8650100") == 6
    assert p.start_variant_for_name("PA8650101") == 8
    assert p.start_variant_for_name(" PA8700001XYZ ") == 8
    assert p.start_variant_for_name("PA8-ABC") is None
    assert p.start_variant_for_name(None) is None


@pytest.mark.parametrize(
    "fn,arg",
    [(p.set_speed, 0), (p.set_speed, 14), (p.set_frequency, 11), (p.set_spin, 7), (p.start_feed, 1)],
)
def test_out_of_range_rejected(fn, arg):
    with pytest.raises(ValueError):
        fn(arg)


def test_parse_notifications():
    assert p.parse_notification(hx("AA 03 57 00 00 00 00 00 00 A5")).kind == "battery"
    fault = p.parse_notification(hx("AA 5E 03 00 00 00 00 00 00 A5"))
    assert fault.kind == "fault" and fault.fault_text == "Out of balls"
