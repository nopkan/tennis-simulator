"""Transport backends: simulated (default) and real Bluetooth LE via bleak (WinRT on Windows)."""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from . import protocol

log = logging.getLogger("dropshot.machine.backend")

NotifyHandler = Callable[[bytes], None]
DisconnectHandler = Callable[[], None]


class MachineBackend(ABC):
    kind: str = "abstract"

    def __init__(self) -> None:
        self.on_notify: NotifyHandler | None = None
        self.on_disconnect: DisconnectHandler | None = None
        self.device_name: str | None = None
        self.device_address: str | None = None
        self.sent: list[str] = []  # recent frames (hex) for diagnostics

    @property
    @abstractmethod
    def connected(self) -> bool: ...

    @abstractmethod
    async def scan(self, timeout: float) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def connect(self, address: str | None = None) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def write(self, data: bytes) -> None: ...

    def _record(self, data: bytes) -> None:
        self.sent.append(protocol.hexstr(data))
        del self.sent[:-50]


class SimulatedBackend(MachineBackend):
    """Behaves like a machine: accepts frames, answers power queries, can inject faults."""

    kind = "simulated"

    def __init__(self) -> None:
        super().__init__()
        self._connected = False
        self.battery = 87

    @property
    def connected(self) -> bool:
        return self._connected

    async def scan(self, timeout: float) -> list[dict[str, Any]]:
        await asyncio.sleep(min(timeout, 0.3))
        return [{"name": "PA8650101SIM", "address": "SIM:00:00:00:00:01", "rssi": -40}]

    async def connect(self, address: str | None = None) -> None:
        await asyncio.sleep(0.1)
        self._connected = True
        self.device_name = "PA8650101SIM"
        self.device_address = address or "SIM:00:00:00:00:01"
        log.info("simulated machine connected")

    async def disconnect(self) -> None:
        self._connected = False
        if self.on_disconnect:
            self.on_disconnect()

    async def write(self, data: bytes) -> None:
        if not self._connected:
            raise ConnectionError("simulated machine not connected")
        self._record(data)
        log.info("SIM <- %s", protocol.hexstr(data))
        if data[1] == protocol.CMD_QUERY_POWER and self.on_notify:
            loop = asyncio.get_running_loop()
            loop.call_later(0.05, self.on_notify, bytes([0xAA, protocol.NOTIFY_BATTERY, self.battery, 0, 0, 0, 0, 0, 0, 0xA5]))

    def inject_fault(self, code: int) -> None:
        if self.on_notify:
            self.on_notify(bytes([0xAA, protocol.NOTIFY_FAULT, code, 0, 0, 0, 0, 0, 0, 0xA5]))


class BleBackend(MachineBackend):
    kind = "ble"

    def __init__(self, cfg: dict[str, Any]) -> None:
        super().__init__()
        self.cfg = cfg
        self._client: Any = None
        self._write_response = True
        self._lock = asyncio.Lock()
        self._last_write = 0.0
        self._min_interval = cfg.get("min_write_interval_ms", 40) / 1000.0

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    async def scan(self, timeout: float) -> list[dict[str, Any]]:
        from bleak import BleakScanner

        prefixes = tuple(self.cfg.get("name_prefixes", ["PA8"]))
        found = await BleakScanner.discover(timeout=timeout, return_adv=True)
        results = []
        for device, adv in found.values():
            name = device.name or adv.local_name or ""
            results.append(
                {
                    "name": name,
                    "address": device.address,
                    "rssi": adv.rssi,
                    "is_pusun": name.startswith(prefixes),
                }
            )
        results.sort(key=lambda d: (not d["is_pusun"], -(d["rssi"] or -999)))
        return results

    async def connect(self, address: str | None = None) -> None:
        from bleak import BleakClient, BleakScanner

        address = address or self.cfg.get("address")
        prefixes = tuple(self.cfg.get("name_prefixes", ["PA8"]))
        timeout = float(self.cfg.get("scan_timeout_s", 8))
        if address:
            device = await BleakScanner.find_device_by_address(address, timeout=timeout)
        else:
            device = await BleakScanner.find_device_by_filter(
                lambda d, adv: (d.name or adv.local_name or "").startswith(prefixes), timeout=timeout
            )
        if device is None:
            raise ConnectionError(f"No PUSUN machine found (address={address}, prefixes={prefixes})")

        def _disconnected(_client: Any) -> None:
            log.warning("BLE disconnected from %s", self.device_name)
            if self.on_disconnect:
                self.on_disconnect()

        client = BleakClient(device, disconnected_callback=_disconnected)
        await client.connect()
        write_uuid = self.cfg["write_uuid"]
        char = client.services.get_characteristic(write_uuid)
        if char is None:
            await client.disconnect()
            raise ConnectionError(f"{device.name}: write characteristic {write_uuid} not found")
        # Prefer acknowledged writes when the characteristic supports them.
        self._write_response = "write" in char.properties

        def _notify(_sender: Any, data: bytearray) -> None:
            if self.on_notify:
                self.on_notify(bytes(data))

        await client.start_notify(self.cfg["notify_uuid"], _notify)
        self._client = client
        self.device_name = device.name
        self.device_address = device.address
        log.info("BLE connected to %s (%s), write_response=%s", device.name, device.address, self._write_response)

    async def disconnect(self) -> None:
        if self._client is not None:
            try:
                await self._client.disconnect()
            finally:
                self._client = None

    async def write(self, data: bytes) -> None:
        if not self.connected:
            raise ConnectionError("machine not connected")
        async with self._lock:
            wait = self._min_interval - (time.monotonic() - self._last_write)
            if wait > 0:
                await asyncio.sleep(wait)
            await self._client.write_gatt_char(self.cfg["write_uuid"], data, response=self._write_response)
            self._last_write = time.monotonic()
            self._record(data)
            log.info("BLE <- %s", protocol.hexstr(data))
