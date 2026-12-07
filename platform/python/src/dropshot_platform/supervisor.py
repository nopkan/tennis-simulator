"""Local process supervisor.

Runs, in order: NATS server -> platform services -> the active game service.
Each Python microservice runs from its own ``.venv`` (created by ``dropshot setup``)
in its own Windows process group so it can be stopped gracefully.

Stop order on Ctrl+C: publish ``platform.shutdown`` (services exit cleanly; the
machine service stops the ball machine) -> Ctrl+Break -> hard kill -> NATS last.
"""

from __future__ import annotations

import asyncio
import contextlib
import glob
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from .bus import Bus
from .config import PlatformConfig, platform_config, repo_root
from .events import SHUTDOWN_SUBJECT, GameActivated, GamesControl
from .games import GameManifest, discover_games

log = logging.getLogger("dropshot.supervisor")

IS_WINDOWS = sys.platform == "win32"
SUPERVISOR_STOP_SUBJECT = "platform.supervisor.stop"


async def request_remote_stop(timeout: float = 20.0) -> bool:
    """Ask a running supervisor to shut everything down safely. Returns True if it went away."""
    import socket

    cfg = platform_config()

    def bus_port_open() -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            return sock.connect_ex((cfg.host, cfg.bus.server.port)) == 0

    if not bus_port_open():
        return True  # nothing running
    bus = Bus("dropshot-down")
    try:
        await asyncio.wait_for(bus.connect(), 5)
    except Exception:  # noqa: BLE001
        return False
    await bus.publish(SUPERVISOR_STOP_SUBJECT, {"reason": "dropshot down"})
    await bus.nc.flush(timeout=2)
    await bus.close()

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not bus_port_open():
            return True
        await asyncio.sleep(0.5)
    return False


def venv_python(project_dir: Path) -> Path:
    sub = "Scripts/python.exe" if IS_WINDOWS else "bin/python"
    return project_dir / ".venv" / sub


def find_executable(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    if IS_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", "")
        patterns = [
            rf"{local}\Microsoft\WinGet\Links\{name}.exe",
            rf"{local}\Microsoft\WinGet\Packages\*\{name}.exe",
            rf"{local}\Microsoft\WinGet\Packages\*\*\{name}.exe",
        ]
        for pattern in patterns:
            matches = sorted(glob.glob(pattern))
            if matches:
                return matches[-1]
    return None


def uv_sync(project_dir: Path, extra: list[str] | None = None) -> None:
    uv = find_executable("uv")
    if not uv:
        raise RuntimeError("uv is not installed. Run scripts/setup.ps1 first.")
    cmd = [uv, "sync", "--project", str(project_dir), *(extra or [])]
    log.info("uv sync %s", project_dir.relative_to(repo_root()))
    subprocess.run(cmd, check=True, cwd=project_dir)


@dataclass
class ManagedProcess:
    name: str
    kind: str  # bus | service | game
    argv: list[str]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    restart: bool = True
    proc: asyncio.subprocess.Process | None = None
    restarts: int = 0
    stopping: bool = False
    started_at: float = 0.0
    _watch: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def start(self, logs_dir: Path) -> None:
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_file = (logs_dir / f"{self.name}.log").open("ab")
        env = os.environ.copy() | self.env
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0
        self.stopping = False
        self.started_at = time.monotonic()
        self.proc = await asyncio.create_subprocess_exec(
            *self.argv,
            cwd=str(self.cwd),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        log_file.close()
        log.info("started %-10s pid=%s", self.name, self.proc.pid)
        self._watch = asyncio.create_task(self._watcher(logs_dir))

    async def _watcher(self, logs_dir: Path) -> None:
        assert self.proc is not None
        code = await self.proc.wait()
        if self.stopping:
            return
        log.warning("%s exited with code %s (see data/logs/%s.log)", self.name, code, self.name)
        if not self.restart:
            return
        uptime = time.monotonic() - self.started_at
        self.restarts = 0 if uptime > 60 else self.restarts + 1
        if self.restarts > 5:
            log.error("%s is crash-looping; giving up. Fix it and restart the platform.", self.name)
            return
        delay = min(10.0, 0.5 * 2**self.restarts)
        await asyncio.sleep(delay)
        if not self.stopping:
            await self.start(logs_dir)

    async def stop(self, graceful_timeout: float = 4.0) -> None:
        self.stopping = True
        if not self.running:
            return
        assert self.proc is not None
        if IS_WINDOWS:
            with contextlib.suppress(Exception):
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            self.proc.terminate()
        try:
            await asyncio.wait_for(self.proc.wait(), graceful_timeout)
        except TimeoutError:
            log.warning("%s did not exit; killing", self.name)
            with contextlib.suppress(ProcessLookupError):
                self.proc.kill()
            await self.proc.wait()
        log.info("stopped %s", self.name)


class Supervisor:
    def __init__(self, game_id: str | None = None, only: list[str] | None = None) -> None:
        self.cfg: PlatformConfig = platform_config()
        self.root = repo_root()
        self.logs = self.root / self.cfg.paths.logs
        self.only = set(only) if only else None
        self.requested_game = game_id if game_id is not None else self.cfg.games.default
        self.bus_proc: ManagedProcess | None = None
        self.services: dict[str, ManagedProcess] = {}
        self.game: ManagedProcess | None = None
        self.game_manifest: GameManifest | None = None
        self.bus = Bus("supervisor")
        self._stop = asyncio.Event()

    # ------------------------------------------------------------------ build

    def _base_env(self, name: str, port: int | None) -> dict[str, str]:
        env = {
            "DROPSHOT_ROOT": str(self.root),
            "DROPSHOT_SERVICE": name,
            "DROPSHOT_BUS_URL": self.cfg.bus.url,
            "DROPSHOT_SUPERVISED": "1",
            "PYTHONUNBUFFERED": "1",
        }
        if port is not None:
            env["DROPSHOT_PORT"] = str(port)
        return env

    def _python_process(
        self, name: str, kind: str, project_dir: Path, module: str, port: int, extra_env=None
    ) -> ManagedProcess:
        python = venv_python(project_dir)
        if not python.exists():
            uv_sync(project_dir)
        env = self._base_env(name, port) | (extra_env or {})
        return ManagedProcess(name, kind, [str(python), "-m", module], project_dir, env)

    def _nats_process(self) -> ManagedProcess:
        server = self.cfg.bus.server
        exe = find_executable(server.executable)
        if not exe:
            raise RuntimeError("nats-server not found. Run scripts/setup.ps1 (winget NATSAuthors.NATSServer).")
        argv = [exe, "-a", server.host, "-p", str(server.port), "-m", str(server.http_port)]
        return ManagedProcess("nats", "bus", argv, self.root)

    # ------------------------------------------------------------------ lifecycle

    async def _wait_for_bus(self, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            try:
                await self.bus.connect()
                return
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                await asyncio.sleep(0.3)
        raise RuntimeError(f"NATS did not come up: {last_error}")

    async def start_game(self, game_id: str | None) -> None:
        if self.game is not None:
            await self.game.stop()
            self.game = None
            self.game_manifest = None
        if game_id:
            games = discover_games()
            if game_id not in games:
                log.error("unknown or disabled game '%s' (known: %s)", game_id, ", ".join(games) or "none")
            else:
                manifest = games[game_id]
                self.game = self._python_process(
                    f"game-{game_id}",
                    "game",
                    manifest.service_dir,
                    manifest.service.module,
                    manifest.service.port,
                    {"DROPSHOT_GAME_ID": game_id},
                )
                await self.game.start(self.logs)
                self.game_manifest = manifest
        await self._announce_game()

    async def _announce_game(self) -> None:
        manifest = self.game_manifest
        event = GameActivated(
            game_id=manifest.id if manifest else None,
            unity_package=manifest.unity.package if manifest else None,
            source="supervisor",
        )
        with contextlib.suppress(Exception):
            await self.bus.publish_event(event)

    async def _announce_loop(self) -> None:
        while not self._stop.is_set():
            await self._announce_game()
            await asyncio.sleep(5.0)

    async def _on_games_control(self, event: GamesControl, _msg) -> None:
        log.info("games control: %s %s", event.action, event.game_id)
        await self.start_game(event.game_id if event.action == "start" else None)

    def _assert_not_running(self) -> None:
        import socket

        ports = [self.cfg.bus.server.port] + [s.port for s in self.cfg.services.values()]
        if self.cfg.controller.enabled:
            ports.append(self.cfg.controller.port)  # tablet app (inside the gateway process)
        busy = []
        for port in ports:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                if sock.connect_ex((self.cfg.host, port)) == 0:
                    busy.append(port)
        if busy:
            raise RuntimeError(
                f"ports already in use: {busy}. Is the platform already running? Run `dropshot down` first."
            )

    async def run(self) -> None:
        self._assert_not_running()
        self.bus_proc = self._nats_process()
        self.bus_proc.restart = True
        await self.bus_proc.start(self.logs)
        await self._wait_for_bus()

        for name, spec in self.cfg.services.items():
            if self.only is not None and name not in self.only:
                continue
            if self.only is None and not spec.autostart:
                continue
            proc = self._python_process(name, "service", self.root / spec.project, spec.module, spec.port)
            self.services[name] = proc
            await proc.start(self.logs)

        await self.bus.subscribe(GamesControl.SUBJECT, GamesControl, self._on_games_control)

        async def _on_stop(*_args) -> None:
            log.info("stop requested over the bus (dropshot down)")
            self.request_stop()

        await self.bus.subscribe_raw(SUPERVISOR_STOP_SUBJECT, _on_stop)
        await self.start_game(self.requested_game)
        announcer = asyncio.create_task(self._announce_loop())

        gw = self.cfg.services.get("gateway")
        print()
        print("  Drop Shot platform is running.")
        if gw and "gateway" in self.services:
            print(f"  Operator dashboard: http://{self.cfg.host}:{gw.port}/")
        print(f"  Logs: {self.logs}")
        print("  Press Ctrl+C to stop everything safely.")
        print()

        await self._stop.wait()
        announcer.cancel()
        await self.shutdown()

    def request_stop(self) -> None:
        self._stop.set()

    async def shutdown(self) -> None:
        log.info("shutting down: asking services to stop (machine will stop feeding)")
        with contextlib.suppress(Exception):
            await self.bus.publish(SHUTDOWN_SUBJECT, {"reason": "supervisor stop"})
            await self.bus.nc.flush(timeout=1)
        await asyncio.sleep(1.5)
        procs = ([self.game] if self.game else []) + list(self.services.values())
        await asyncio.gather(*(p.stop() for p in procs), return_exceptions=True)
        await self.bus.close()
        if self.bus_proc:
            await self.bus_proc.stop()


def run_supervisor(game_id: str | None, only: list[str] | None) -> None:
    sup = Supervisor(game_id=game_id, only=only)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    main = loop.create_task(sup.run())
    try:
        loop.run_until_complete(main)
    except KeyboardInterrupt:
        sup.request_stop()
        loop.run_until_complete(main)
    finally:
        loop.close()
