import asyncio

from dropshot_machine import protocol as p
from dropshot_machine.backends import SimulatedBackend
from dropshot_machine.controller import MachineController
from dropshot_platform.events import MachineCommand

SAFETY = {"arm_required": True, "arm_timeout_s": 60, "stop_on_fault": True, "stop_on_startup": True}


async def make() -> tuple[MachineController, SimulatedBackend]:
    backend = SimulatedBackend()
    ctl = MachineController(backend, SAFETY, {})
    ctl.bind_loop()
    await ctl.connect()
    return ctl, backend


async def test_connect_sends_stop_first():
    _, backend = await make()
    assert backend.sent[0] == p.hexstr(p.stop())


async def test_start_refused_until_armed():
    ctl, backend = await make()
    ack = await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    assert not ack.accepted and "armed" in ack.reason
    await ctl.arm()
    ack = await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    assert ack.accepted and ctl.running
    # simulated device name PA8650101SIM -> firmware variant 8; vendor follows start with 0x66
    assert backend.sent[-2:] == [p.hexstr(p.start_feed(8)), p.hexstr(p.apply_settings())]


async def test_start_refused_when_firmware_variant_unknown():
    backend = SimulatedBackend()
    ctl = MachineController(backend, SAFETY, {})
    ctl.bind_loop()
    await ctl.connect()
    backend.device_name = "PUSUN"
    await ctl.arm()
    ack = await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    assert not ack.accepted and "start_variant" in ack.reason
    ctl.start_variant_cfg = 6
    ack = await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    assert ack.accepted and backend.sent[-2] == p.hexstr(p.start_feed(6))


async def test_bus_requests_only_from_active_game_with_permission():
    ctl, _ = await make()
    await ctl.arm()
    await ctl.set_active_game("drill", may_feed=False)
    ack = await ctl.execute(MachineCommand(action="start", requested_by="other"), from_bus=True)
    assert not ack.accepted and "active game" in ack.reason
    ack = await ctl.execute(MachineCommand(action="start", requested_by="drill"), from_bus=True)
    assert not ack.accepted and "not allowed" in ack.reason
    await ctl.set_active_game("drill", may_feed=True)
    ack = await ctl.execute(MachineCommand(action="start", requested_by="drill"), from_bus=True)
    assert ack.accepted


async def test_stop_always_allowed_and_fault_stops_machine():
    ctl, backend = await make()
    await ctl.arm()
    await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    backend.inject_fault(3)
    await asyncio.sleep(0.05)
    assert ctl.fault is not None and ctl.fault.code == 3
    assert not ctl.running
    assert backend.sent[-1] == p.hexstr(p.stop())
    ack = await ctl.execute(MachineCommand(action="start", requested_by="operator"), from_bus=False)
    assert not ack.accepted


async def test_game_change_stops_feeding():
    ctl, backend = await make()
    await ctl.arm()
    await ctl.set_active_game("a", may_feed=True)
    await ctl.execute(MachineCommand(action="start", requested_by="a"), from_bus=True)
    await ctl.set_active_game("b", may_feed=True)
    assert not ctl.running and backend.sent[-1] == p.hexstr(p.stop())


async def test_disconnect_disarms():
    ctl, backend = await make()
    await ctl.arm()
    await backend.disconnect()
    await asyncio.sleep(0.01)
    assert not ctl.armed
