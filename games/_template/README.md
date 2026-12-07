# __GAME_NAME__ (`__GAME_ID__`)

TODO: describe the game - goal, how a point is scored, how a session ends.

## Folder

| Path | What | Owner |
|---|---|---|
| `game.yaml` | manifest: id, ports, Unity package, machine permissions | Claude |
| `service/` | Python microservice: rules, scoring, session state (`game.__GAME_ID__.*` on the bus) | Claude |
| `unity/` | Unity package `com.dropshot.game.__GAME_ID__`: scene logic in `Runtime/__GAME_CLASS__Game.cs` | Claude |
| `unity/Runtime/Resources/Games/__GAME_ID__/` | game-specific models/textures loaded by name | Codex |
| `art/` | art brief + editable sources (`.blend`, concept images) | Codex |

## Run

```powershell
dropshot up --game __GAME_ID__
```

Then open `unity/DropShotHost` in Unity and press Play (or switch games from the dashboard).

## Who is authoritative

- Vision service: measured physical ball (shot.handoff)
- Unity (`__GAME_CLASS__Game.cs`): virtual flight, landing, in/out -> publishes `game.__GAME_ID__.result`
- Game service (`service/`): score, rounds, session summary -> publishes `game.__GAME_ID__.state`
