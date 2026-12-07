"""Versioned event contracts shared by every service, game and the Unity host.

These pydantic models are the single source of truth. ``dropshot schemas`` exports
them to ``contracts/schemas/*.json`` so Unity (C#) and Codex can read the shapes.

Conventions (see master context section 12):
- Units are SI. Coordinates are ``RoomXYZ_m`` unless a field says otherwise.
- ``*_monotonic_ns`` values are measurement timestamps; ``ts_utc`` is for reporting only.
- ``measurement_kind`` / ``impact_kind`` always say whether a value was measured or predicted.
- Bump ``SCHEMA_VERSION`` on any breaking change and record it in docs/decision-log.md.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def monotonic_ns() -> int:
    return time.monotonic_ns()


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:16]}"


class EventBase(BaseModel):
    """Common envelope fields. Unknown fields are ignored for forward compatibility."""

    model_config = ConfigDict(extra="ignore")

    SUBJECT: ClassVar[str] = ""

    schema_version: int = SCHEMA_VERSION
    event_id: str = Field(default_factory=lambda: new_id("evt-"))
    source: str = ""
    ts_utc: str = Field(default_factory=utc_now_iso)


# --------------------------------------------------------------------------- vision

MeasurementKind = Literal["measured", "predicted", "synthetic"]
ImpactKind = Literal[
    "measured_near_screen", "interpolated_near_screen", "predicted", "synthetic", "invalid"
]


class TrackUpdate(EventBase):
    """High-rate, disposable 3D track sample. Never use for scoring."""

    SUBJECT: ClassVar[str] = "vision.track.update"
    event: Literal["track.update"] = "track.update"
    session_id: str | None = None
    track_id: str
    sequence: int
    capture_monotonic_ns: int
    coordinate_frame: Literal["RoomXYZ_m"] = "RoomXYZ_m"
    calibration_id: str
    position_m: tuple[float, float, float]
    velocity_mps: tuple[float, float, float]
    camera_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reprojection_error_px: float | None = None
    measurement_kind: MeasurementKind = "measured"


class ShotHandoff(EventBase):
    """Exactly one per accepted outgoing shot. Consumers must dedupe on ``shot_id``."""

    SUBJECT: ClassVar[str] = "vision.shot.handoff"
    event: Literal["shot.handoff"] = "shot.handoff"
    session_id: str | None = None
    shot_id: str
    track_id: str
    impact_monotonic_ns: int
    coordinate_frame: Literal["RoomXYZ_m"] = "RoomXYZ_m"
    calibration_id: str
    screen_contact_m: tuple[float, float, float]
    screen_uv: tuple[float, float] | None = None
    velocity_mps: tuple[float, float, float]
    speed_kph: float
    impact_kind: ImpactKind
    confidence: float = Field(ge=0.0, le=1.0)
    spin_rpm: float | None = None
    quality_flags: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- machine (PUSUN)

MachineAction = Literal[
    "start",          # begin feeding with the current settings (requires armed)
    "stop",           # always allowed, even when disarmed
    "set_speed",      # level 1..13
    "set_frequency",  # level 1..10
    "set_spin",       # -6..6
    "aim",            # aim_lr 210..2370, aim_ud 500..4500 (raw machine units)
    "query_power",
]


class MachineCommand(EventBase):
    """Request to the machine service. Sent with NATS request/reply on ``machine.command``.

    Arming is NOT a bus command: only the operator can arm via the gateway/dashboard.
    """

    SUBJECT: ClassVar[str] = "machine.command"
    event: Literal["machine.command"] = "machine.command"
    action: MachineAction
    level: int | None = None
    spin: int | None = Field(default=None, ge=-6, le=6)
    aim_lr: int | None = Field(default=None, ge=210, le=2370)
    aim_ud: int | None = Field(default=None, ge=500, le=4500)
    requested_by: str = "unknown"


class MachineAck(EventBase):
    event: Literal["machine.ack"] = "machine.ack"
    command_event_id: str
    accepted: bool
    reason: str = ""


class MachineFault(BaseModel):
    code: int
    text: str
    at_utc: str = Field(default_factory=utc_now_iso)


class MachineStatus(EventBase):
    SUBJECT: ClassVar[str] = "machine.status"
    event: Literal["machine.status"] = "machine.status"
    backend: Literal["simulated", "ble"]
    connected: bool
    device_name: str | None = None
    device_address: str | None = None
    armed: bool
    running: bool
    battery_raw: int | None = None
    last_fault: MachineFault | None = None
    settings: dict[str, int | None] = Field(default_factory=dict)


# --------------------------------------------------------------------------- session / games


class SessionControl(EventBase):
    SUBJECT: ClassVar[str] = "session.control"
    event: Literal["session.control"] = "session.control"
    action: Literal["start", "pause", "resume", "end"]
    session_id: str
    game_id: str | None = None
    player_id: str | None = None


class GameState(EventBase):
    """Free-form state a game service publishes for Unity/dashboard (``game.<id>.state``)."""

    event: Literal["game.state"] = "game.state"
    game_id: str
    session_id: str | None = None
    state: dict = Field(default_factory=dict)

    @staticmethod
    def subject_for(game_id: str) -> str:
        return f"game.{game_id}.state"


class GameShotResult(EventBase):
    """Unity is authoritative for virtual results; it publishes these (``game.<id>.result``)."""

    event: Literal["game.shot_result"] = "game.shot_result"
    game_id: str
    shot_id: str
    session_id: str | None = None
    landing_m: tuple[float, float] | None = None
    result: Literal["in", "out", "net", "target_hit", "miss", "unknown"] = "unknown"
    score_delta: int = 0
    details: dict = Field(default_factory=dict)

    @staticmethod
    def subject_for(game_id: str) -> str:
        return f"game.{game_id}.result"


# --------------------------------------------------------------------------- platform


class ServiceHealth(EventBase):
    event: Literal["platform.health"] = "platform.health"
    service: str
    status: Literal["starting", "ok", "degraded", "fault"]
    port: int | None = None
    pid: int | None = None
    details: dict = Field(default_factory=dict)

    @staticmethod
    def subject_for(service: str) -> str:
        return f"platform.health.{service}"


class GamesControl(EventBase):
    SUBJECT: ClassVar[str] = "platform.games.control"
    event: Literal["platform.games.control"] = "platform.games.control"
    action: Literal["start", "stop"]
    game_id: str | None = None


class GameActivated(EventBase):
    SUBJECT: ClassVar[str] = "platform.games.active"
    event: Literal["platform.games.active"] = "platform.games.active"
    game_id: str | None
    unity_package: str | None = None


class UiState(EventBase):
    """Player-facing UI state shared by the projector (Unity) and the tablet controller."""

    SUBJECT: ClassVar[str] = "platform.ui.state"
    event: Literal["platform.ui.state"] = "platform.ui.state"
    language: str = "en"
    languages: list[str] = Field(default_factory=lambda: ["en", "th", "zh"])
    controllers_connected: int = 0
    controller_url: str | None = None     # http://<pc-lan-ip>:8780/ for the tablet
    pairing_pin: str | None = None        # shown on the projector so a tablet can pair


SHUTDOWN_SUBJECT = "platform.shutdown"

ALL_EVENT_MODELS: tuple[type[EventBase], ...] = (
    TrackUpdate,
    ShotHandoff,
    MachineCommand,
    MachineAck,
    MachineStatus,
    SessionControl,
    GameState,
    GameShotResult,
    ServiceHealth,
    GamesControl,
    GameActivated,
    UiState,
)
