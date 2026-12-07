# com.dropshot.art — shared art (owned by Codex)

Everything here is loaded by name through `Resources`, so code never needs to change when art arrives.
The **projector** (Unity) and the **tablet controller** both use these files. The tablet loads them
from the PC at `http://<pc>:8780/art/shared/<path below DropShot/>`.

| Resources path (load key) | File | Used by | Spec | Status |
|---|---|---|---|---|
| `DropShot/TennisBall` | `Runtime/Resources/DropShot/TennisBall.fbx` | `SceneKit.SpawnBall` | see docs/codex-art-pipeline.md | delivered · 1,984 tris · 1024 × 1024 base color and normal maps · original Drop Shot artwork |
| `DropShot/Court` | `Runtime/Resources/DropShot/Court.fbx` | `SceneKit.BuildCourt` | ITF hard court, lines, net, posts; see pipeline doc | delivered · 3,528 tris · 6 solid-color materials, no texture maps · original Drop Shot artwork |
| `DropShot/UI/Logo` | `Runtime/Resources/DropShot/UI/Logo.png` | home screen (projector + tablet) | 1024 × 512, transparent; original "DROP SHOT" wordmark + simple ball mark; white + lime | delivered · 1024 × 512 sRGB RGBA · original Drop Shot artwork |
| `DropShot/UI/AppIcon` | `Runtime/Resources/DropShot/UI/AppIcon.png` | tablet home-screen icon | 512 × 512, full-bleed square (Android crops a circle: keep the mark inside the centre 70%) | delivered · 512 × 512 sRGB, opaque · original Drop Shot artwork |
| `DropShot/UI/HomeBackground` | `Runtime/Resources/DropShot/UI/HomeBackground.png` | home screen (projector + tablet) | 1920 × 1080, dark night-court mood, lime light accents, **no text**, calm centre area for tiles | delivered · 1920 × 1080 sRGB RGB · original Drop Shot artwork |
| `DropShot/UI/Icons/<name>` | `Runtime/Resources/DropShot/UI/Icons/<name>.png` | tablet controls, projector HUD | 128 × 128, white glyph on transparent, 8 px safe margin, consistent 10 px stroke. Names: `speed`, `frequency`, `spin`, `aim`, `play`, `stop`, `home`, `language`, `machine`, `battery`, `arm`, `warning` | delivered · 12 PNGs at 128 × 128, sRGB RGBA · original Drop Shot artwork |

Rules: real-world scale (1 unit = 1 m), +Y up, +Z forward (into the virtual court), origin at the
court centre on the ground for `Court` and at the centre for `TennisBall`. Keep editable sources
(`.blend`, `.svg`, scripts) under `art-src~/`. The `~` makes Unity skip that folder. Full brief:
`docs/codex-art-pipeline.md`.

Tennis ball review note. Blender reimport verified the 0.067 m diameter and centred pivot. The FBX
has unit root scale and zero root rotation. Unity licensing blocked the editor preview. Claude can
confirm the imported transform, URP material and projector appearance in `DropShotHost`.

`art-src~/Court.blend` contains the editable court and the home-background lighting scene.
The logo, app icon and 12 glyphs have editable SVGs in `art-src~/UI/`. Review PNGs are in
`art-src~/previews/`. The court uses blue acrylic, teal runoff and a mesh net with a white headband.
Blender reimport verified the outside line dimensions, net heights and triangle count. The FBX root
has unit scale and zero rotation. Unity's licensing client timed out during the editor check.
[ITF court dimensions and line widths](https://www.itftennis.com/media/7221/2026-rules-of-tennis-english.pdf#page=5)

## Requests for Claude

- In `SceneKit.BuildCourt`, place the loaded model at local Z `SceneKit.NetZ` so its centre pivot
  aligns with the gameplay net and baselines. The fallback court already uses that offset.
- In `DropShotHost`, confirm the imported court is at unit scale with zero root rotation, with
  its length along Z and its six materials rendering correctly in URP. Review the line and net
  contrast on the projector.
