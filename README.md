# Drop Shot — Tennis Simulator

A local tennis simulator platform for the Drop Shot facility. Everything runs on one Windows
PC: cameras track the real ball, the RTX GPU runs the models, Unity draws the game on the
projector, and the PUSUN Smart Pro ball machine feeds balls over Bluetooth.

The project specification is
[DROP_SHOT_TENNIS_SIMULATOR_MASTER_CONTEXT.md](DROP_SHOT_TENNIS_SIMULATOR_MASTER_CONTEXT.md).
This repository is the platform every game is built on, plus the first game, **Practice Mode**.
More games are added with `dropshot new-game`.

Two devices: the **PC** does all processing and drives the **projector**, which shows everything
(speed, flight, landing, stats). An **Android tablet** runs the **Drop Shot Controller** app
(`apps/controller-android`, an APK) and is only a controller: pick a game, pick EN / ไทย / 中文,
drive the ball machine. It talks to the PC over Wi-Fi.

| Role | Who | Reads |
|---|---|---|
| Architect, platform code, game logic, models | Claude Code | [CLAUDE.md](CLAUDE.md) |
| Graphics, 3D models, UI art, VFX, audio | Codex (ChatGPT) | [AGENTS.md](AGENTS.md) |

## Quick start (PowerShell)

First time on a new PC (installs uv, NATS, Python 3.12, all service environments):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Run the platform (NATS + services; the projector starts on the home screen). Ctrl+C stops
everything safely; the ball machine is told to STOP first.

```powershell
.\scripts\dropshot.ps1 up
```

- Tablet: build the app once (`.\scripts\build-controller-apk.ps1`, needs Android Studio), then
  scan the QR on the projector: it offers the APK and opens the app with the PIN. The firewall
  rule and the details are in [docs/setup-windows.md](docs/setup-windows.md) step 7.
- Operator dashboard: http://127.0.0.1:8700/ (this PC only).

From another window:

```powershell
.\scripts\dropshot.ps1 status
```

```powershell
.\scripts\dropshot.ps1 down
```

No cameras, machine or Unity are needed to try it. By default, vision is **synthetic** (a
**Demo shot** button on the tablet, a shot button on the dashboard) and the machine is
**simulated**.

## Commands

| Command | What it does |
|---|---|
| `dropshot setup` | create/refresh every service and game venv, export JSON schemas |
| `dropshot up [--game ID] [--no-game] [--only a,b]` | run NATS, services and a game |
| `dropshot down` | stop a running platform safely from another window |
| `dropshot status` | health of every service and game |
| `dropshot games` | list discovered games |
| `dropshot new-game ID --name "Name"` | scaffold `games/ID` (service + Unity package + art brief) |
| `dropshot schemas` | export event JSON Schemas to `contracts/schemas` |
| `dropshot doctor` | check uv, NATS, GPU, Unity, Blender, Codex, venvs |

`scripts\dropshot.ps1 <command>` runs any of these without activating anything.

## Layout

```text
config/              platform.yaml, machine.yaml, inference.yaml, room/cameras *.example.yaml
platform/python/     dropshot-platform: config, event contracts, NATS bus, service base, supervisor, CLI
platform/unity/      com.dropshot.core (runtime shared by all games), com.dropshot.art (shared art)
platform/i18n/       en.json, th.json, zh.json: platform text for projector and tablet
services/gateway/    operator dashboard + REST + Unity bridge (WebSocket + UDP)        :8700
                     controller API for the tablet app, APK install page, pairing      :8780 LAN
apps/controller-android/  Drop Shot Controller: Android tablet app (Kotlin, Jetpack Compose)
services/machine/    PUSUN Bluetooth bridge with operator arming and safety STOPs       :8710
services/vision/     ball tracking (synthetic now; Hikrobot cameras later)              :8720
services/inference/  NVIDIA GPU model host (PyTorch CUDA), plugin per model             :8730
games/_template/     copied by `dropshot new-game`
games/<id>/          one folder per game: game.yaml (incl. tablet buttons), service/ (rules),
                     unity/ (visuals), i18n/ (EN/TH/ZH), art/
games/practice/      Practice Mode: live speed, flight, landing and stats on the projector
unity/DropShotHost/  the one Unity project; each game is a local UPM package
contracts/           JSON Schemas of every bus event (generated)
models/              model weights (gitignored), one folder per inference plugin
data/                logs, sessions, recordings (gitignored)
docs/                architecture, decisions, PUSUN protocol, how-tos
```

## Status

| Part | State |
|---|---|
| Platform, bus, supervisor, dashboard | working, tested end to end |
| Tablet controller app (find PC, pairing, EN/TH/ZH, game list, PUSUN panel) | PC side (API, install page) tested; Android app written, see `apps/controller-android/README.md` for its build state; **not yet run on a real tablet** |
| Practice Mode | service tested with demo shots; Unity projector screen (all the information) type-checked against the editor DLLs, **not yet run in the Unity editor** (licence sign-in needed) |
| Game template + `sandbox` smoke-test game | working (Python side); operator-only |
| GPU inference service | working on RTX 5060 Ti (CUDA 13.2, PyTorch cu132) |
| Vision | synthetic source only; Hikrobot adapter waits for cameras and the MVS SDK |
| PUSUN machine | simulated by default; BLE protocol reverse-engineered from the vendor app, **not yet bench-tested** |
| Art | Codex delivered ball, court, logo, app icon, home background, icons, Practice tile, landing ring and arena |

Read next: [docs/architecture.md](docs/architecture.md), [docs/adding-a-game.md](docs/adding-a-game.md),
[docs/setup-windows.md](docs/setup-windows.md), [docs/pusun-ble-protocol.md](docs/pusun-ble-protocol.md).
