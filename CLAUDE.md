# CLAUDE.md — architect and code owner

Claude Code is the **main architect** of Drop Shot. Claude owns platform code, services, game
logic (Python rules and Unity C#), models, contracts, tests and docs. Codex owns art (see
[AGENTS.md](AGENTS.md)). Specification: `DROP_SHOT_TENNIS_SIMULATOR_MASTER_CONTEXT.md`.
Treat its PROPOSED/TBD items as hypotheses.

## Ground rules

- Stay on the branch the user is on. Do not create or switch branches unless asked.
- Run `dropshot doctor` and the tests before saying something works. Say clearly what is
  simulated and what is measured.
- Never claim hardware was tested unless it was: cameras, PUSUN BLE, projector alignment.
- Everything listens on 127.0.0.1 only, except the tablet controller API (`controller.port`,
  8780), which needs a paired token from any non-local client (install page and discovery are
  public and carry nothing secret). Never add operator functions
  (BLE scan, fault simulation, device revocation, inference) to the controller app.
- Every player-facing word goes through i18n (EN/TH/ZH, default EN), on the projector and the
  tablet. Art never contains text.
- On this PC the Claude desktop app's shell is MSIX-virtualized. Writes under `AppData` (uv
  Python installs, caches, npm globals) are invisible outside Claude. Ask the user to run such
  installs in their own terminal. Repo folders, `Program Files` and winget packages are real.

## Architecture in one paragraph

Native Windows processes (no Docker: Bluetooth, USB3 cameras, the GPU and Unity need direct
hardware access) talk over a local NATS bus. `dropshot up` starts NATS, the platform services
(gateway, machine, vision, inference), and one game service. Unity is one host project
(`unity/DropShotHost`) and each game is a UPM package that the GameHost finds by reflection. Unity
talks only to the gateway: WebSocket for reliable events, UDP for track updates. The Android
tablet runs the Drop Shot Controller app (`apps/controller-android`, Kotlin + Compose, an APK) and
is a controller only: game, language, PUSUN. All information is on the projector; the tablet gets
no `game.*` data. It talks to the gateway's controller API on the LAN
(`services/gateway/.../controller.py`). Details are in
[docs/architecture.md](docs/architecture.md), and decisions with their reasons are in
[docs/decision-log.md](docs/decision-log.md).

## Where things go

| Change | Place |
|---|---|
| New event or field | `platform/python/src/dropshot_platform/events.py`, then `dropshot schemas`, then mirror it in `platform/unity/com.dropshot.core/Runtime/Contracts.cs` and `contracts/README.md` |
| Shared Python helpers | `platform/python` (every service depends on it, editable) |
| Shared Unity runtime | `platform/unity/com.dropshot.core` |
| New platform service | `services/<name>/` + an entry in `config/platform.yaml` |
| New model | `services/inference/src/dropshot_inference/plugins/<name>.py` with `@register`; weights go in `models/<name>/` |
| New game | `dropshot new-game <id>` — never copy another game by hand |
| Game rules | `games/<id>/service/src/game_<id>/rules.py` (pure, unit-tested) |
| Game visuals/behaviour | `games/<id>/unity/Runtime/` |
| Tablet buttons for a game | `controller:` in `games/<id>/game.yaml` (+ `POST /actions/<id>` on its service); no per-game tablet code |
| Tablet app itself | `apps/controller-android` (build: `scripts/build-controller-apk.ps1`); bump `versionCode` and `API_VERSION` / `CONTROLLER_API_VERSION` together when the API changes |
| Player text | `platform/i18n/<lang>.json` or `games/<id>/i18n/<lang>.json` (all three languages, same keys) |
| Art requests for Codex | `games/<id>/art/brief.md` or the table in `platform/unity/com.dropshot.art/README.md` |

## Safety rules for the ball machine (do not weaken)

- `stop` is always allowed. STOP is sent on connect, shutdown, disarm, arm expiry, fault, BLE
  loss, game change, and when the last tablet controller goes silent while feeding (dead-man).
- `start` needs ARM, which is REST-only and never from the bus: the operator dashboard or a
  paired tablet (after a confirm dialog), 30-minute expiry. It also needs no uncleared fault and,
  for bus requests, the active game's `machine.may_request_feeds: true`.
- Unity may only publish `game.*` and `session.control`. Machine commands go through the
  gateway `machine` op and the same checks.
- Frames must reproduce vendor-app bytes exactly. See [docs/pusun-ble-protocol.md](docs/pusun-ble-protocol.md).

## Working with Codex

Codex is installed as the Codex desktop app, which bundles a scriptable CLI. To hand art work
to it:

```powershell
.\tools\codex-art.ps1 -Brief games\<id>\art\brief.md
```

Codex must follow AGENTS.md and change only art paths. Review its diff. Code changes it makes
outside art folders get reverted.

## Tests

```powershell
.\scripts\dropshot.ps1 doctor
```

Each project has its own venv and tests, for example
`services\machine\.venv\Scripts\python.exe -m pytest services\machine\tests`.
`scripts\test-all.ps1` runs every suite.
