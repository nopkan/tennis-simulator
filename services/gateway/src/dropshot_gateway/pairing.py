"""Tablet pairing: a short-lived 6-digit PIN (shown on the projector and the operator dashboard)
is exchanged once for a long random device token. Only SHA-256 hashes of tokens are stored."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_FAILURES = 5
FAILURE_WINDOW_S = 60.0
LOCKOUT_S = 60.0


class PairingError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code  # invalid | locked | disabled


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass
class PairingStore:
    path: Path
    pin_ttl_s: float = 600.0
    clock: Any = time.monotonic
    devices: dict[str, dict[str, Any]] = field(default_factory=dict)
    _pin: str = ""
    _pin_expires: float = 0.0
    _failures: dict[str, list[float]] = field(default_factory=dict)
    _locked_until: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.path.is_file():
            self.devices = json.loads(self.path.read_text(encoding="utf-8")).get("devices", {})
        self.rotate_pin()

    # ------------------------------------------------------------------ PIN

    def rotate_pin(self) -> str:
        self._pin = f"{secrets.randbelow(1_000_000):06d}"
        self._pin_expires = self.clock() + self.pin_ttl_s
        return self._pin

    def current_pin(self) -> str:
        if self.clock() >= self._pin_expires:
            self.rotate_pin()
        return self._pin

    def pin_expires_in(self) -> float:
        return max(0.0, self._pin_expires - self.clock())

    # ------------------------------------------------------------------ pairing

    def pair(self, pin: str, name: str, client: str) -> tuple[str, str]:
        now = self.clock()
        if self._locked_until.get(client, 0.0) > now:
            raise PairingError("locked", "too many attempts")
        if not hmac.compare_digest(str(pin).strip(), self.current_pin()):
            recent = [t for t in self._failures.get(client, []) if now - t < FAILURE_WINDOW_S] + [now]
            self._failures[client] = recent
            if len(recent) >= MAX_FAILURES:
                self._locked_until[client] = now + LOCKOUT_S
                self._failures[client] = []
            raise PairingError("invalid", "wrong or expired PIN")
        self._failures.pop(client, None)
        token = secrets.token_urlsafe(32)
        device_id = "tab-" + secrets.token_hex(4)
        self.devices[device_id] = {
            "name": (name or "Tablet").strip()[:40],
            "token_sha256": _hash(token),
            "paired_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "client": client,
        }
        self._save()
        self.rotate_pin()  # a PIN pairs exactly one tablet
        return device_id, token

    def verify(self, token: str | None) -> str | None:
        if not token:
            return None
        digest = _hash(token)
        for device_id, info in self.devices.items():
            if hmac.compare_digest(info.get("token_sha256", ""), digest):
                return device_id
        return None

    def revoke(self, device_id: str) -> bool:
        removed = self.devices.pop(device_id, None) is not None
        if removed:
            self._save()
        return removed

    def listing(self) -> list[dict[str, Any]]:
        return [
            {"id": device_id, "name": info.get("name"), "paired_utc": info.get("paired_utc")}
            for device_id, info in self.devices.items()
        ]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"devices": self.devices}, indent=2), encoding="utf-8")
        tmp.replace(self.path)
