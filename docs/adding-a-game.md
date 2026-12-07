# Adding a game

One command creates everything: the manifest, a Python microservice, a Unity package, and an art brief.

```powershell
.\scripts\dropshot.ps1 new-game target-drill --name "Target Drill"
```

This:

1. Copies `games/_template` to `games/target-drill`, replacing the tokens (`__GAME_ID__`,
   `__GAME_NAME__`, `__GAME_PY__` → `game_target_drill`, `__GAME_CLASS__` → `TargetDrill`,
   `__GAME_PORT__` → the next free port from 8800).
2. Registers `com.dropshot.game.target-drill` in `unity/DropShotHost/Packages/manifest.json`.
3. Creates the service venv (`uv sync`).

Run it:

```powershell
.\scripts\dropshot.ps1 up --game target-drill
```

You can also start the platform normally and pick it in the tablet app (or click **Activate** on
the dashboard). New games need no APK rebuild: the app reads the game list and each game's
buttons from the PC.

## What to edit

| File | Purpose |
|---|---|
| `game.yaml` | name, `requires`, `machine.may_request_feeds`, default machine settings, `enabled`, `listed` (on the player home screen), `order` (tile position), `controller` (below) |
| `game.yaml` `controller:` | what the tablet app shows while the game runs: `machine_panel` (PUSUN controls), `demo_shot` (while there are no cameras), `actions` (buttons: `{id, label, confirm}`). A press reaches your service as `POST /actions/<id>`; the label is `game.<id>.<label>` in i18n. The tablet is a controller only: put every number, chart and animation on the projector |
| `i18n/en.json`, `th.json`, `zh.json` | every player-facing word, same keys in all three (tests enforce it). `name` and `description` appear on the home tiles. Read them as `game.<id>.<key>` (`Localization.G(GameId, "key")` in Unity) |
| `service/src/game_<id>/rules.py` | pure scoring/state logic; keep it free of I/O so it is unit-testable |
| `service/src/game_<id>/__main__.py` | bus wiring: subscribes to `vision.shot.handoff`, `game.<id>.result`, `session.control`; publishes `game.<id>.state` |
| `service/tests/` | pytest for the rules |
| `unity/Runtime/<Class>Game.cs` | visuals and per-shot behaviour; override `OnActivated`, `OnShot`, `OnSession`, `OnDeactivated` |
| `art/brief.md` | what Codex should make; load keys under `Games/<id>/...`. Ask for a `Tile.png` (1280 × 720, no text) for the home screen |

## Rules a game must follow

- Use only events from `contracts/`. A new event goes into `dropshot_platform/events.py` first
  (see [CLAUDE.md](../CLAUDE.md)).
- Be idempotent per `shot_id`. The base classes already drop duplicates, so keep it that way.
- Never talk to hardware. Ask the machine through `MachineCommand` (Python bus request, or
  `RequestMachine` in Unity). It is refused unless `may_request_feeds: true` **and** the
  operator has armed the machine.
- No hard-coded player text, on either screen. Images never contain words (Codex rule): titles
  are drawn by code in the active language.
- Optional: `GET /demo-shot` on the game service returns `{speed_kph, azimuth_deg,
  elevation_deg}` for the tablet's **Demo shot** button (see Practice Mode); otherwise the
  gateway picks random values.
- Every `controller.actions` id needs a `POST /actions/<id>` route on the service (Practice:
  `/actions/reset`) and a label in all three languages (a test checks the labels).
- Load art only by load key, for example
  `SceneKit.InstantiateArtOr("Games/<id>/Thing", PrimitiveType.Cube, parent, color)`. That way the
  game runs with a primitive before Codex delivers the art.

## Updating or removing a game

- Update: edit its folder. Other games are untouched. Bump `version` in `game.yaml` and
  `unity/package.json`.
- Disable: `enabled: false` in `game.yaml`. Then it is not listed or started.
- Remove: delete `games/<id>` and its line in `unity/DropShotHost/Packages/manifest.json`.

## Test

```powershell
games\<id>\service\.venv\Scripts\python.exe -m pytest games\<id>\service\tests
```

Practice Mode (`games/practice`) is the full reference: rules + flight model with tests, tablet
controls in `game.yaml`, projector visuals, three languages and Codex art. The sandbox game (`games/sandbox`) is
the minimal platform smoke test (`listed: false`, operator-only).
