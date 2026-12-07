# Practice Mode (`practice`)

Free practice with the PUSUN ball machine. The player sets the machine up in the tablet app
(same controls as the vendor app: mode, direction, START/STOP, frequency, speed, spin), presses
START, and hits the fed balls into the screen. The tablet is only the controller; for every shot
the **projector** shows:

- the speed at the screen (km/h),
- the virtual flight into the court (ball with a trail),
- where it lands (ring) and the result: IN / NET / LONG / WIDE, plus zone (service box, mid
  court, deep), clearance over the net and depth past the net,
- the last 10 shots (colour = result, number = km/h),
- session stats: shots, % in, net, out, average and top speed, balls per minute, best streak,
  a landing heat map (last 40) and a speed histogram,
- the machine as set from the tablet (state, speed, frequency, spin, battery).

No scoring and no end condition: a session starts when the game is picked on the tablet and
ends when the player goes home. **Reset stats** (tablet, asks first) starts over.

## Folder

| Path | What | Owner |
|---|---|---|
| `game.yaml` | manifest: id, port 8801, Unity package, `listed: true`, `order: 10`; tablet controls: machine panel, demo shot, **Reset stats** | Claude |
| `service/src/game_practice/flight.py` | flight model (gravity + drag, net plane, first bounce), in/out/zone; same model as Unity's `BallFlight` | Claude |
| `service/src/game_practice/rules.py` | stats; pure, unit-tested | Claude |
| `service/src/game_practice/__main__.py` | bus wiring; publishes `game.practice.shot` and `game.practice.state`; `GET /demo-shot`, `POST /actions/reset` | Claude |
| `i18n/{en,th,zh}.json` | player text | Claude |
| `unity/Runtime/PracticeGame.cs` | projector: court, arena, ball + trail, landing rings, HUD with all the information | Claude |
| `unity/Runtime/Resources/Games/practice/` | `Tile.png`, `LandingMarker.fbx`, `Environment.fbx` | Codex |
| `art/` | art brief, `.blend` sources, previews | Codex |

## Run

```powershell
.\scripts\dropshot.ps1 up
```

In the tablet app pick **Practice Mode** and tap **Demo shot** while there are no cameras (or use
the operator dashboard on this PC). Unity (`unity/DropShotHost`, Play) shows the projector view.

## Who is authoritative

- Vision service: the measured ball at the screen (`vision.shot.handoff`).
- Game service: the virtual flight, landing, result and stats (`game.practice.shot`,
  `game.practice.state`). Unity starts its own ball at once for low latency and puts the landing
  ring at the service's landing point.
- Machine: only through the tablet's machine panel (`may_request_feeds: false`; the game never
  feeds by itself).

## Not verified yet

- Flight has no spin, and drag is 0 until it is fitted from recorded flights, so landings are
  plausible, not measured.
- Unity screen compiles against the editor DLLs but has not been run in the editor.
