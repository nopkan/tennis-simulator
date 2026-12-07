# Art brief: Sandbox (platform smoke test) (`sandbox`)

Owner: **Codex** (graphics, 3D models, UI art, VFX, audio). Architect/code: **Claude**.
Read first: `AGENTS.md`, `docs/codex-art-pipeline.md`.

## Game in one line

TODO (Claude fills this in when the game is designed).

## Deliverables

| Load key (Resources path) | Deliver to | Description | Status |
|---|---|---|---|
| `Games/sandbox/Environment` | `unity/Runtime/Resources/Games/sandbox/Environment.fbx` | venue around the court for this game | todo |

Shared items (ball, court) come from `platform/unity/com.dropshot.art` - do not duplicate them here.

## Constraints

- Real scale (1 unit = 1 m), +Y up, +Z into the virtual court, FBX for Unity, PNG textures.
- Projector output: high contrast, no fine detail that disappears at ~10 m viewing distance.
- Keep `.blend` sources in `art/src/`, renders/previews in `art/previews/`.
