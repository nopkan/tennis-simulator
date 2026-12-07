# Codex art pipeline

Codex (the OpenAI Codex app on this PC) makes every visual and audio element. Claude writes the
code and the briefs. The contract between them is a **load key**: a path under a Unity
`Resources` folder. Code loads by that key and falls back to a primitive when the file is missing,
so art can arrive at any time without code changes.

## Flow

```mermaid
flowchart LR
  C[Claude writes brief<br/>games/&lt;id&gt;/art/brief.md] --> X[Codex reads AGENTS.md + brief]
  X --> B[Blender source<br/>art/src/*.blend]
  B --> F[FBX/PNG into<br/>Runtime/Resources/...]
  F --> U[Unity loads by key<br/>replaces primitive]
  X --> S[brief Status = delivered]
  S --> R[Claude reviews diff + in-game look]
```

## Where art goes

| Kind | Load key | File |
|---|---|---|
| Shared (all games) | `DropShot/<Name>` | `platform/unity/com.dropshot.art/Runtime/Resources/DropShot/<Name>.fbx` |
| One game | `Games/<id>/<Name>` | `games/<id>/unity/Runtime/Resources/Games/<id>/<Name>.fbx` |
| Shared source | – | `platform/unity/com.dropshot.art/art-src~/<Name>.blend` |
| Game source | – | `games/<id>/art/src/<Name>.blend` |
| Previews | – | `art-src~/previews/` or `games/<id>/art/previews/` |

## Needed now (shared)

| Load key | Description | Spec |
|---|---|---|
| `DropShot/TennisBall` | tennis ball | 0.067 m diameter, pivot at centre, optic-yellow felt with the classic seam curve, ≤ 2k tris, 1024 px textures |
| `DropShot/Court` | hard court, ITF lines, net, posts | doubles 10.97 × 23.77 m, singles 8.23 m, net 0.914 m at centre / 1.07 m at posts; origin at court centre on the ground; Z along the length; high contrast for projection |

## UI art (projector + Android tablet)

The same PNGs serve both screens. Unity loads them from `Resources`, and the tablet app loads
them from the PC at `/art/shared/...` and `/art/games/<id>/...`.

- **No text inside images.** All UI text is shown in English, Thai and Chinese by code.
- Palette: background `#0B0F14`, panels `#151B23`, lime accent `#C6F432`, green `#2FA84F`, warning
  red `#FF4D5E`, text `#F2F5F7`. The style follows Drop Shot's current controller: dark, flat,
  rounded panels, lime/green highlights.
- PNG, sRGB. Icons are white on transparent so code can tint them. Card and background art is opaque.
- Keep editable sources (SVG, `.blend`, render scripts) next to the matching `art-src~/` or `art/src/`.

## Handing work to Codex

The Codex desktop app bundles a CLI that Claude can run headless:

```powershell
.\tools\codex-art.ps1 -Brief platform\unity\com.dropshot.art\README.md
```

The script finds `codex.exe` (on PATH or inside the Codex app's install folder) and runs
`codex exec` in this repository with workspace-write sandboxing and a prompt that says: read
AGENTS.md and the brief, then deliver. It writes Codex's final message to
`data/logs/codex-art-<time>.md`. The first run may ask you to sign in to Codex/ChatGPT. Sign in
yourself in the Codex app, then run it again.

If you prefer to chat with Codex or ChatGPT yourself, paste this:

> You are the art owner for this repository. Read `AGENTS.md` and
> `docs/codex-art-pipeline.md`, then deliver what `<brief path>` asks for. Change only the art
> paths AGENTS.md allows. Use Blender headless
> (`C:\Program Files\Blender Foundation\Blender 5.3\blender.exe -b -P <script>`) for 3D assets.
> When done, update the brief's Status column and list what you delivered.

## Review checklist (Claude)

- Only allowed paths changed (`git status`). Revert anything else.
- Scale and axes are right in Unity (ball 0.067 m, court lines meet the ITF positions).
- Triangle and texture budgets are met. Contrast holds at projector distance.
- License is recorded for anything not made from scratch.
