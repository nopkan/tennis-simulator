"""``dropshot`` command line.

    dropshot setup                 create/refresh every service + game venv, export schemas
    dropshot up [--game ID]        run NATS + services + game (Ctrl+C stops safely)
    dropshot down                  stop a running platform from another window
    dropshot status                health of every running service
    dropshot games                 list discovered games
    dropshot new-game ID --name N  scaffold games/ID from games/_template
    dropshot schemas               export event JSON Schemas to contracts/schemas
    dropshot doctor                check tools, GPU, Bluetooth, Unity, Codex
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .config import platform_config, repo_root
from .events import ALL_EVENT_MODELS
from .games import GAME_ID_RE, discover_games, games_dir
from .supervisor import find_executable, request_remote_stop, run_supervisor, uv_sync, venv_python

UNITY_PROJECT = Path("unity/DropShotHost")
TEMPLATE_TOKENS = ("__GAME_ID__", "__GAME_NAME__", "__GAME_PY__", "__GAME_CLASS__", "__GAME_PORT__")
TEXT_SUFFIXES = {
    ".py", ".toml", ".yaml", ".yml", ".md", ".json", ".cs", ".asmdef", ".txt", ".gitignore", ".meta",
    ".js", ".css", ".html",
}


# ---------------------------------------------------------------------------- helpers


def _projects() -> list[Path]:
    root = repo_root()
    cfg = platform_config()
    projects = [root / "platform/python"]
    projects += [root / spec.project for spec in cfg.services.values()]
    projects += [m.service_dir for m in discover_games(include_disabled=True).values()]
    return projects


def find_codex() -> str | None:
    """Codex CLI on PATH, else the one bundled in the Codex desktop app (MSIX; folder not listable)."""
    found = find_executable("codex")
    if found or sys.platform != "win32":
        return found
    try:
        location = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    exe = Path(location) / "app/resources/codex.exe" if location else None
    return str(exe) if exe and exe.exists() else None


def export_schemas() -> Path:
    out = repo_root() / "contracts/schemas"
    out.mkdir(parents=True, exist_ok=True)
    for model in ALL_EVENT_MODELS:
        schema = model.model_json_schema()
        name = model.model_fields["event"].default
        (out / f"{name}.schema.json").write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return out


# ---------------------------------------------------------------------------- commands


def cmd_setup(args: argparse.Namespace) -> int:
    root = repo_root()
    for sub in ("data", "data/logs", "data/sessions", "data/recordings", "models"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    failed: list[str] = []
    for project in _projects():
        if args.only and project.name not in args.only and project.parent.name not in args.only:
            continue
        try:
            uv_sync(project)
        except subprocess.CalledProcessError:
            failed.append(str(project.relative_to(root)))
    out = export_schemas()
    print(f"schemas exported to {out.relative_to(root)}")
    if failed:
        print("FAILED:", ", ".join(failed))
        return 1
    print("setup complete")
    return 0


def cmd_up(args: argparse.Namespace) -> int:
    only = args.only.split(",") if args.only else None
    game = "" if args.no_game else args.game
    try:
        run_supervisor(game_id=game, only=only)
    except RuntimeError as exc:
        print(f"cannot start: {exc}")
        return 1
    return 0


def cmd_down(_args: argparse.Namespace) -> int:
    import asyncio

    if asyncio.run(request_remote_stop()):
        print("platform stopped (machine was told to STOP first)")
        return 0
    print("platform did not stop in time - close its window or press Ctrl+C there")
    return 1


def cmd_status(_args: argparse.Namespace) -> int:
    import httpx

    cfg = platform_config()
    targets = {name: spec.port for name, spec in cfg.services.items()}
    targets |= {f"game-{g.id}": g.service.port for g in discover_games().values()}
    for name, port in targets.items():
        try:
            data = httpx.get(f"http://{cfg.host}:{port}/health", timeout=1.0).json()
            print(f"  {name:<18} {data.get('status', '?'):<9} :{port}  {json.dumps(data.get('details', {}))[:90]}")
        except Exception:  # noqa: BLE001
            print(f"  {name:<18} {'down':<9} :{port}")
    return 0


def cmd_games(_args: argparse.Namespace) -> int:
    for manifest in discover_games(include_disabled=True).values():
        flag = "" if manifest.enabled else " (disabled)"
        print(f"  {manifest.id:<20} :{manifest.service.port}  {manifest.name}{flag}")
    return 0


def _next_game_port() -> int:
    used = {m.service.port for m in discover_games(include_disabled=True).values()}
    for port in range(8800, 8900):
        if port not in used:
            return port
    raise RuntimeError("no free game port in 8800-8899")


def _register_unity_package(package: str, game_id: str) -> None:
    manifest_path = repo_root() / UNITY_PROJECT / "Packages/manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data.setdefault("dependencies", {})[package] = f"file:../../../games/{game_id}/unity"
    data["dependencies"] = dict(sorted(data["dependencies"].items()))
    manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cmd_new_game(args: argparse.Namespace) -> int:
    game_id = args.id
    if not GAME_ID_RE.match(game_id):
        print("game id must be kebab-case, e.g. target-drill")
        return 2
    dest = games_dir() / game_id
    if dest.exists():
        print(f"{dest} already exists")
        return 2
    template = games_dir() / "_template"
    words = re.split(r"[-]", game_id)
    values = {
        "__GAME_ID__": game_id,
        "__GAME_NAME__": args.name or " ".join(w.capitalize() for w in words),
        "__GAME_PY__": "game_" + game_id.replace("-", "_"),
        "__GAME_CLASS__": "".join(w.capitalize() for w in words),
        "__GAME_PORT__": str(args.port or _next_game_port()),
    }

    def render(text: str) -> str:
        for token in TEMPLATE_TOKENS:
            text = text.replace(token, values[token])
        return text

    for src in template.rglob("*"):
        if any(part in {".venv", "__pycache__"} for part in src.parts):
            continue
        rel = Path(render(str(src.relative_to(template))))
        target = dest / rel
        if src.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in TEXT_SUFFIXES or src.name in TEXT_SUFFIXES:
            target.write_text(render(src.read_text(encoding="utf-8")), encoding="utf-8")
        else:
            shutil.copy2(src, target)

    package = f"com.dropshot.game.{game_id}"
    _register_unity_package(package, game_id)
    print(f"created games/{game_id} (port {values['__GAME_PORT__']}, unity package {package})")
    if not args.no_sync:
        uv_sync(dest / "service")
    print(f"run it:  dropshot up --game {game_id}")
    return 0


def cmd_schemas(_args: argparse.Namespace) -> int:
    print(export_schemas())
    return 0


def cmd_doctor(_args: argparse.Namespace) -> int:
    root = repo_root()
    ok = True

    def check(label: str, passed: bool, detail: str = "") -> None:
        nonlocal ok
        ok &= passed
        print(f"  [{'OK' if passed else '!!'}] {label:<28} {detail}")

    for tool in ("uv", "nats-server", "git", "node", "nvidia-smi", "unity"):
        path = find_executable(tool)
        check(tool, path is not None, path or "not found")
    blender = next(iter(sorted(Path("C:/Program Files/Blender Foundation").glob("Blender*/blender.exe"))), None)
    check("blender", blender is not None, str(blender or "not found"))
    codex = find_codex()
    check("codex", codex is not None, str(codex or "not found (install the Codex app)"))

    # tablet app (apps/controller-android): Android Studio brings the JDK; its wizard the SDK
    jdk = Path(os.environ.get("JAVA_HOME") or "C:/Program Files/Android/Android Studio/jbr")
    check("android studio jdk", (jdk / "bin/java.exe").is_file(), str(jdk) if (jdk / "bin/java.exe").is_file()
          else "not found - winget install Google.AndroidStudio (your own terminal), open it once")
    sdks = [Path(os.environ["ANDROID_HOME"])] if os.environ.get("ANDROID_HOME") else [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk", Path("C:/Android/Sdk")]
    sdk = next((s for s in sdks if (s / "platforms").is_dir()), None)
    check("android sdk", sdk is not None, str(sdk) if sdk
          else "not found - finish the Android Studio setup wizard")
    apk = root / platform_config().paths.data / "downloads/DropShotController.apk"
    check("tablet app (APK)", apk.is_file(), str(apk.relative_to(root)) if apk.is_file()
          else "not built - run scripts\\build-controller-apk.ps1")

    smi = find_executable("nvidia-smi")
    if smi:
        out = subprocess.run(
            [smi, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True,
        ).stdout.strip()
        check("GPU", bool(out), out)

    for project in _projects():
        label = f"venv {project.relative_to(root)}"
        python = venv_python(project)
        if not python.exists():
            check(label, False, "missing - run: dropshot setup")
            continue
        try:
            run = subprocess.run([str(python), "-c", "import sys; print(sys.version.split()[0])"],
                                 capture_output=True, text=True, timeout=30)
            ok_run, detail = run.returncode == 0, (run.stdout or run.stderr).strip()[:80]
        except (OSError, subprocess.SubprocessError) as exc:
            ok_run, detail = False, str(exc)[:80]
        if not ok_run:
            detail += "  -> run scripts\\setup.ps1 (installs the pinned Python)"
        check(label, ok_run, detail)

    unity_ver = (root / UNITY_PROJECT / "ProjectSettings/ProjectVersion.txt")
    if unity_ver.exists():
        check("unity project version", True, unity_ver.read_text(encoding="utf-8").splitlines()[0])
    print()
    print("  all good" if ok else "  some checks failed (see !! above)")
    return 0 if ok else 1


# ---------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(prog="dropshot", description="Drop Shot simulator platform")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("setup", help="create/refresh all venvs and export schemas")
    p.add_argument("--only", nargs="*", help="limit to these project folder names")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("up", help="run the platform")
    p.add_argument("--game", default=None, help="game id to activate (default: config games.default)")
    p.add_argument("--no-game", action="store_true", help="run platform services only")
    p.add_argument("--only", help="comma separated service names to run")
    p.set_defaults(func=cmd_up)

    sub.add_parser("down", help="stop a running platform safely").set_defaults(func=cmd_down)
    sub.add_parser("status", help="service health").set_defaults(func=cmd_status)
    sub.add_parser("games", help="list games").set_defaults(func=cmd_games)

    p = sub.add_parser("new-game", help="scaffold a new game from games/_template")
    p.add_argument("id")
    p.add_argument("--name")
    p.add_argument("--port", type=int)
    p.add_argument("--no-sync", action="store_true")
    p.set_defaults(func=cmd_new_game)

    sub.add_parser("schemas", help="export JSON schemas").set_defaults(func=cmd_schemas)
    sub.add_parser("doctor", help="environment checks").set_defaults(func=cmd_doctor)

    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
