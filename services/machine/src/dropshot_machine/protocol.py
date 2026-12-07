"""PUSUN Smart Pro (PA8 / PT7 / PT8) BLE frame protocol.

Reverse-engineered from the vendor Android app ``com.pusun.pusuntennis``
(``MainActivitys7New`` - the activity the vendor app opens for ``PA8*`` machines, and the
one Drop Shot's patched V8-V12 builds modify). Source references are in
docs/pusun-ble-protocol.md. NOT vendor documented: verify each frame on the bench.

Every command is 10 bytes::

    AA  CMD  b2 b3 b4 b5 b6 b7  b8  A5
         |   '---- payload ---'  '- usually XOR(CMD, b2..b7); a few vendor frames differ

Builders below reproduce the vendor app's bytes exactly (including the frames whose last
byte is not the XOR) because those are the bytes the vendor app sends to the machine.
Tests in tests/test_protocol.py pin every builder to the vendor source line it mirrors.
"""

from __future__ import annotations

from dataclasses import dataclass

START = 0xAA
END = 0xA5

CMD_FREQUENCY = 0x61
CMD_SPIN = 0x62
CMD_SPEED = 0x63
CMD_APPLY = 0x66
CMD_QUERY_POWER = 0x67
CMD_START = 0x6A
CMD_STOP = 0x6B
CMD_AIM = 0x6C
CMD_PROGRAM = 0x6D  # drill program upload (6 frames) - documented, not implemented yet

NOTIFY_BATTERY = 0x03
NOTIFY_DEBUG = 0x30
NOTIFY_FAULT = 0x5E

# Frequency slider level 1..10 -> byte (vendor ``frequentNums``; likely feed interval in 0.1 s).
FREQUENCY_BYTES: tuple[int, ...] = (88, 78, 68, 58, 48, 38, 33, 28, 23, 18)
# Speed slider level 1..13 -> byte (vendor ``veloNums``) and the label the vendor UI shows (``veloTins``).
SPEED_BYTES: tuple[int, ...] = (45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 105)
SPEED_UI_LABELS: tuple[int, ...] = (20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140)

SPIN_MIN, SPIN_MAX = -6, 6
AIM_LR_MIN, AIM_LR_MAX, AIM_LR_STEP = 210, 2370, 60     # left/right raw units
AIM_UD_MIN, AIM_UD_MAX, AIM_UD_STEP = 500, 4500, 100    # down/up raw units
AIM_DEFAULT_UD = 1600

# Feed start. The vendor app (MainActivitys7New.dealSpinvaryStartEvent) sends
# ``AA 6A vv 00 00 00 00 00 6F A5`` ~320 ms after uploading a 0x6D drill program, then 0x66.
# ``vv`` depends on the machine firmware: BLE name characters [3:9] read as a number
# < 650101 -> 0x06, otherwise 0x08. Last byte is 0x6F for both (not the XOR).
# UNVERIFIED: whether 0x6A alone (without a 0x6D program upload) feeds with the current
# speed/frequency/spin/aim. Bench-test before relying on it.
START_VARIANT_OLD = 0x06
START_VARIANT_NEW = 0x08
START_SERIAL_THRESHOLD = 650101

FAULT_TEXT: dict[int, str] = {
    1: "Wheel jam / ball stuck (type 1)",
    2: "Gate jam / ball stuck (type 2)",
    3: "Out of balls",
}


def xor_checksum(cmd: int, payload: list[int]) -> int:
    value = cmd
    for byte in payload:
        value ^= byte
    return value & 0xFF


def frame(cmd: int, payload: list[int], last: int | None = None) -> bytes:
    """Build ``AA cmd payload(6) last A5``. ``last`` defaults to the XOR checksum."""
    if len(payload) != 6:
        raise ValueError("payload must be exactly 6 bytes")
    if any(not 0 <= b <= 0xFF for b in payload):
        raise ValueError("payload bytes must be 0..255")
    check = xor_checksum(cmd, payload) if last is None else last & 0xFF
    return bytes([START, cmd & 0xFF, *payload, check, END])


def _level(value: int, table: tuple[int, ...], name: str) -> int:
    if not 1 <= value <= len(table):
        raise ValueError(f"{name} level must be 1..{len(table)}")
    return table[value - 1]


def set_frequency(level: int) -> bytes:
    return frame(CMD_FREQUENCY, [_level(level, FREQUENCY_BYTES, "frequency"), 0, 0, 0, 0, 0])


def set_speed(level: int) -> bytes:
    return frame(CMD_SPEED, [_level(level, SPEED_BYTES, "speed"), 0, 0, 0, 0, 0])


def set_spin(spin: int) -> bytes:
    if not SPIN_MIN <= spin <= SPIN_MAX:
        raise ValueError(f"spin must be {SPIN_MIN}..{SPIN_MAX}")
    if spin == 0:
        return frame(CMD_SPIN, [0, 0, 0, 0, 0, 0])
    direction = 1 if spin > 0 else 2
    return frame(CMD_SPIN, [direction, abs(spin) * 5, 0, 0, 0, 0])


def aim(lr: int, ud: int) -> bytes:
    if not AIM_LR_MIN <= lr <= AIM_LR_MAX:
        raise ValueError(f"aim lr must be {AIM_LR_MIN}..{AIM_LR_MAX}")
    if not AIM_UD_MIN <= ud <= AIM_UD_MAX:
        raise ValueError(f"aim ud must be {AIM_UD_MIN}..{AIM_UD_MAX}")
    # Vendor app sends last byte 0x01 for this command (not the XOR).
    return frame(CMD_AIM, [(lr >> 8) & 0xFF, lr & 0xFF, (ud >> 8) & 0xFF, ud & 0xFF, 0, 0], last=0x01)


def apply_settings() -> bytes:
    # Vendor app sends this ~5-50 ms after most setting changes; last byte is 0x67 in the app.
    return frame(CMD_APPLY, [0, 0, 0, 0, 0, 0], last=0x67)


def query_power() -> bytes:
    return frame(CMD_QUERY_POWER, [0, 0, 0, 0, 0, 0])


def start_variant_for_name(name: str | None) -> int | None:
    """Firmware variant byte for the start frame, from the advertised BLE name (e.g. PA8650123)."""
    if not name:
        return None
    digits = name.strip()[3:9]
    if len(digits) != 6 or not digits.isdigit():
        return None
    return START_VARIANT_OLD if int(digits) < START_SERIAL_THRESHOLD else START_VARIANT_NEW


def start_feed(variant: int) -> bytes:
    if variant not in (START_VARIANT_OLD, START_VARIANT_NEW):
        raise ValueError("start variant must be 0x06 or 0x08")
    return frame(CMD_START, [variant, 0, 0, 0, 0, 0], last=0x6F)


def stop() -> bytes:
    return frame(CMD_STOP, [0, 0, 0, 0, 0, 0])


@dataclass(frozen=True)
class Notification:
    kind: str            # battery | fault | debug | unknown
    code: int
    value: int | None
    raw: bytes

    @property
    def fault_text(self) -> str | None:
        if self.kind != "fault" or self.value is None:
            return None
        return FAULT_TEXT.get(self.value, f"Unknown fault {self.value}")


def parse_notification(data: bytes) -> Notification:
    if len(data) < 3:
        return Notification("unknown", -1, None, bytes(data))
    code = data[1]
    value = data[2]
    if code == NOTIFY_BATTERY:
        return Notification("battery", code, value, bytes(data))
    if code == NOTIFY_FAULT:
        return Notification("fault", code, value, bytes(data))
    if code == NOTIFY_DEBUG:
        return Notification("debug", code, value, bytes(data))
    return Notification("unknown", code, value, bytes(data))


def hexstr(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)
