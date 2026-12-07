# Art brief: Practice Mode (`practice`)

Owner: **Codex** (graphics, 3D models, UI art, VFX, audio). Architect/code: **Claude**.
Read first: `AGENTS.md`, `docs/codex-art-pipeline.md`.

## Game in one line

The PUSUN machine feeds balls and the player hits them into the projection screen. The projector
shows each shot flying on into a virtual court: an arc, its speed in km/h, and an animated
marker where it lands. Recent landings stay on the court as a fading heat map. The coach controls the
machine from an Android tablet.

## Deliverables

| Load key (Resources path) | Deliver to | Description | Status |
|---|---|---|---|
| `Games/practice/Tile` | `unity/Runtime/Resources/Games/practice/Tile.png` | 1280 × 720 home-screen card for Practice Mode, shown on projector and tablet. A ball arcing over a court toward a glowing landing ring, from the player's viewpoint. **No text** (the name is added in 3 languages by code). Keep the left 40% darker so a white title stays readable. | delivered · 1280 × 720 sRGB PNG · original Drop Shot art for project use |
| `Games/practice/LandingMarker` | `unity/Runtime/Resources/Games/practice/LandingMarker.fbx` | landing ring, 0.6 m outer diameter, 0.1 m ring width, 0.01 m thick, pivot at centre on the ground (y = 0). One material named `LandingMarker` (white base colour; code tints it lime/red/grey and animates scale and fade). ≤ 500 tris. | delivered · 480 tris · 0 textures · original Drop Shot art for project use |
| `Games/practice/Environment` | `unity/Runtime/Resources/Games/practice/Environment.fbx` | the venue around the court for the projector view: dark indoor arena, back wall and side walls with subtle lime accent strips, light rigs, low barriers. **Leave the court area free**: nothing inside the doubles court + 4 m margin, and nothing between the player's eye (about 1.6 m above the near baseline) and the far baseline. Same origin as `DropShot/Court` (court centre, ground). ≤ 150k tris, ≤ 4 textures at 2048 px. | delivered · 3,732 tris · 0 textures · original Drop Shot art for project use |

Shared items (ball, court, logo, icons) come from `platform/unity/com.dropshot.art`. Do not
duplicate them here.

## Constraints

- Real scale (1 unit = 1 m), +Y up, +Z into the virtual court, FBX for Unity, PNG textures.
- Projector output: high contrast, no fine detail that disappears at ~10 m viewing distance.
- Palette: background `#0B0F14`, panels `#151B23`, lime accent `#C6F432`, green `#2FA84F`, warning red `#FF4D5E`.
- Keep `.blend` sources in `art/src/`, renders/previews in `art/previews/`.

## Requests for Claude

- Instantiate `Games/practice/Environment` at the court-centre transform with identity local transforms. The arena uses eight solid-colour materials and modeled light fixtures.
- Load `Games/practice/LandingMarker` at the first-bounce point. Bind the white `LandingMarker` slot to a transparent URP material for per-shot colour and alpha animation.
- Wire `Games/practice/Tile` into the Practice card on the projector and tablet. Place the localized title over the dark left 40%.
- Verify the two FBX roots at unit scale and zero rotation in the host and check the projector framing. Blender round-trip and FBX bounds checks passed. Unity 6000.3.30f1 exited during the isolated import check because it could not connect to its licensing client.
