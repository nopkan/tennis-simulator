# Sandbox (platform smoke test) (`sandbox`)

TODO: describe the game - goal, how a point is scored, how a session ends.

## Folder

| Path | What | Owner |
|---|---|---|
| `game.yaml` | manifest: id, ports, Unity package, machine permissions | Claude |
| `service/` | Python microservice: rules, scoring, session state (`game.sandbox.*` on the bus) | Claude |
| `unity/` | Unity package `com.dropshot.game.sandbox`: scene logic in `Runtime/SandboxGame.cs` | Claude |
| `unity/Runtime/Resources/Games/sandbox/` | game-specific models/textures loaded by name | Codex |
| `art/` | art brief + editable sources (`.blend`, concept images) | Codex |

## Run

```powershell
dropshot up --game sandbox
```

Then open `unity/DropShotHost` in Unity and press Play (or switch games from the dashboard).

## Who is authoritative

- Vision service: measured physical ball (shot.handoff)
- Unity (`SandboxGame.cs`): virtual flight, landing, in/out -> publishes `game.sandbox.result`
- Game service (`service/`): score, rounds, session summary -> publishes `game.sandbox.state`
