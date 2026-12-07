"""Pure game rules - no I/O, so they are easy to unit test. Replace with the real game."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Rules:
    shots: int = 0
    score: int = 0
    speeds_kph: list[float] = field(default_factory=list)
    results: dict[str, int] = field(default_factory=dict)
    _seen_shots: set[str] = field(default_factory=set)
    _scored_shots: set[str] = field(default_factory=set)

    def reset(self) -> None:
        self.__init__()  # type: ignore[misc]

    def on_shot(self, shot_id: str, speed_kph: float, quality_flags: list[str]) -> bool:
        """A measured shot reached the screen. Returns False for duplicates (must be ignored)."""
        if shot_id in self._seen_shots:
            return False
        self._seen_shots.add(shot_id)
        self.shots += 1
        self.speeds_kph.append(speed_kph)
        return True

    def on_result(self, shot_id: str, result: str, score_delta: int) -> bool:
        """Unity resolved the virtual flight. Returns False for duplicates."""
        if shot_id in self._scored_shots:
            return False
        self._scored_shots.add(shot_id)
        self.results[result] = self.results.get(result, 0) + 1
        self.score += score_delta
        return True

    def snapshot(self) -> dict[str, Any]:
        return {
            "shots": self.shots,
            "score": self.score,
            "max_speed_kph": max(self.speeds_kph, default=None),
            "avg_speed_kph": round(sum(self.speeds_kph) / len(self.speeds_kph), 1) if self.speeds_kph else None,
            "results": self.results,
        }
