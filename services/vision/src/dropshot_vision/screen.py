"""Screen geometry helpers (RoomXYZ_m, screen plane Y = 0, normal +Y into the room)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScreenArea:
    left_x_m: float
    width_m: float
    bottom_z_m: float
    height_m: float

    @classmethod
    def from_room(cls, room: dict) -> "ScreenArea":
        s = room["room"]["screen"]
        return cls(
            float(s["active_left_x_m"]),
            float(s["active_width_m"]),
            float(s["active_bottom_z_m"]),
            float(s["active_height_m"]),
        )

    def uv(self, x: float, z: float) -> tuple[float, float]:
        """Normalized screen coords: origin top-left, u right, v down."""
        u = (x - self.left_x_m) / self.width_m
        v = 1.0 - (z - self.bottom_z_m) / self.height_m
        return (u, v)

    def contains(self, x: float, z: float) -> bool:
        u, v = self.uv(x, z)
        return 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0
