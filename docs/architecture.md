# Architecture

Everything runs on the single facility PC (Windows 11 Pro, RTX 5060 Ti 16 GB). It needs no cloud or
internet at runtime. Every port binds to `127.0.0.1`, except the tablet controller app on
`0.0.0.0:8780` (pairing required).

Two devices, one brain: the **PC** does all processing and drives the **projector** (Unity), which
shows everything the player looks at. The **Android tablet** runs the Drop Shot Controller app
(APK, `apps/controller-android`) and is a controller only: it picks the game and the language and
drives the PUSUN machine through the PC over Wi-Fi.

```mermaid
flowchart LR
  subgraph PC[Facility PC]
    NATS[(NATS bus<br/>:4222)]
    SUP[dropshot up<br/>supervisor]
    GW[gateway :8700<br/>dashboard + Unity bridge]
    MACH[machine :8710<br/>PUSUN BLE bridge]
    VIS[vision :8720<br/>cameras / synthetic]
    INF[inference :8730<br/>CUDA models]
    GAME[game service :88xx<br/>rules for active game]
    UNITY[Unity DropShotHost<br/>core + game package]
  end
  CAM[Hikrobot cameras] --> VIS
  MACH <-- BLE --> PUSUN[PUSUN Smart Pro]
  UNITY --> PROJ[Projector]
  SUP -. starts/stops .-> GW & MACH & VIS & INF & GAME
  GW <--> NATS
  MACH <--> NATS
  VIS <--> NATS
  INF <--> NATS
  GAME <--> NATS
  UNITY <-- WebSocket /ws/unity --> GW
  GW -- UDP 51001 track.update --> UNITY
  OP[Operator browser] --> GW
  TAB[Android tablet<br/>Drop Shot Controller APK] -- Wi-Fi :8780 paired --> GW
```

## Processes

| Process | Project | Port | Job |
|---|---|---|---|
| NATS | winget `NATSAuthors.NATSServer` | 4222 (monitor 8222) | message bus |
| gateway | `services/gateway` | 8700 (+ 8780 LAN) | dashboard, REST for operator, Unity WebSocket/UDP bridge, game switching; controller API for the tablet app, APK install page, pairing, UI language, dead-man STOP |
| machine | `services/machine` | 8710 | only owner of the PUSUN connection and its safety rules |
| vision | `services/vision` | 8720 | track updates + shot handoff; synthetic source now, Hikrobot later |
| inference | `services/inference` | 8730 | GPU model host; one plugin per model; capped at 50% VRAM |
| game-&lt;id&gt; | `games/<id>/service` | 8800–8899 | rules and scoring for the active game |
| Unity | `unity/DropShotHost` | – | rendering and physics continuation on the projector |

`dropshot up` is the supervisor. Its start order is NATS, then the services in `config/platform.yaml`
(each from its own `.venv`, in its own process group), then the active game. It restarts crashed
processes with backoff and gives up after 5 quick crashes. It stops in this order: publish
`platform.shutdown` (the machine sends STOP), Ctrl+Break, kill, and NATS last.
`dropshot down` asks a running supervisor to do the same through `platform.supervisor.stop`.

## One game = one folder = one microservice + one Unity package

```text
games/<id>/
  game.yaml        manifest: id, port, requires, Unity package, machine permissions, listed/order,
                   controller: what the tablet shows (machine panel, demo shot, game buttons)
  service/         Python microservice (own venv); pure rules in rules.py + bus wiring in __main__.py
  unity/           UPM package com.dropshot.game.<id>; class with [DropShotGame("<id>")]; all visuals
  i18n/            en.json, th.json, zh.json (player text; default language EN)
  art/             brief.md for Codex, src/ (blend), previews/
```

Only one game is active at a time. With none active, the projector shows the home screen
(`HomeScreen.cs`: tiles, language, QR / PIN for the tablet) and the tablet app shows the game list.
Picking a game on the tablet (or the dashboard, or `platform.games.control`) switches games.
The supervisor stops the old game service, starts the new one, and announces
`platform.games.active`. Unity's GameHost swaps to the matching `[DropShotGame]` class, and the
machine service STOPs any feeding on every change. Shared things (bus, vision, machine, GPU models,
core Unity runtime, shared art) live once in `platform/` and `services/`.

## Data flow of one shot

1. vision publishes `vision.track.update` at the camera rate (synthetic: 200 Hz). The gateway relays
   each one to Unity over UDP 51001, and losing one is fine.
2. When the ball reaches the screen plane, vision publishes one `vision.shot.handoff` (position,
   velocity, impact UV, quality flags) with a unique `shot_id`.
3. The gateway forwards the handoff over the WebSocket. Unity's `DropShotGameBase` drops duplicate
   `shot_id`s and calls the game's `OnShot`. `SceneKit.SpawnBall` continues the flight with
   `BallFlight` (gravity, drag, bounce, net), and the game publishes `game.<id>.result`.
4. The game service scores it, which is also idempotent per `shot_id`, and publishes `game.<id>.state`.
   The dashboard, Unity and the tablet show it.

Practice Mode computes the flight in its service instead (`game_practice/flight.py`, same model as
`BallFlight`) and publishes `game.practice.shot` with result, zone, landing and flight samples, so
the projector places the landing ring on the spot the stats count. None of this goes to the tablet.

## Coordinates

Room frame `RoomXYZ` (metres, the master context §3.2): X runs left to right as the player faces the
screen (0–6.5), Y is the distance away from the screen (screen plane Y = 0, player around 10), and
Z is the height above the floor. Unity: `(X - screenCenterX, Z - floorZ, -Y)`
for points and `(vx, vz, -vy)` for velocities (`RoomSpace.cs`), so +Z in Unity goes *into* the
virtual court. `ScreenProjection` builds an off-axis frustum from the player's eye to the physical
screen rectangle, so the projected court lines up with the room.

## GPU

`services/inference` is the only process that loads models on the GPU. It uses PyTorch 2.15 cu132
for Blackwell sm_120. It sets `torch.cuda.set_per_process_memory_fraction(0.5)` so Unity always
keeps VRAM headroom, because the master context records an HDMI-dropout concern on this PC. Other
services call models through `inference.<name>` (NATS request/reply) or `POST /infer/<name>`.

## Ball machine

`services/machine` is the only process that may talk to the PUSUN. The backend is `simulated`
(default) or `ble` (bleak/WinRT). The rules are in [CLAUDE.md](../CLAUDE.md#safety-rules-for-the-ball-machine-do-not-weaken),
and the frame protocol is in [pusun-ble-protocol.md](pusun-ble-protocol.md).

The tablet app's machine panel copies the vendor app's layout (mode row, DIR pad, START/STOP,
Freq / Speed / Spin). Its calls go through the gateway's REST proxy to the same machine endpoints
as the dashboard, so the same checks apply. Only *Fixed* mode works: the other modes need the drill
upload (`0x6D`), which is not bench-tested. The PC holds the BLE link, so the vendor app on the
tablet must stay disconnected.

## Tablet controller (Android app)

`apps/controller-android` is a Kotlin + Jetpack Compose app (`com.dropshot.controller`, min
Android 8). Screens: find the PC (scans its own /24 for `GET /api/discover`, or type the address),
pair (PIN), home (game tiles), and the active game (PUSUN panel + the buttons the game declares in
`game.yaml` `controller:`). Language chips on every screen; the projector follows. Player text is
the PC's i18n catalog (bundled copy of `platform/i18n` until it connects).

On the PC, `services/gateway/src/dropshot_gateway/controller.py` serves the API on
`0.0.0.0:8780`, plus an install page that offers the APK (`scripts/build-controller-apk.ps1` puts
it in `data/downloads/`). Pairing, auth, the WebSocket feed and the heartbeat/dead-man STOP are in
[contracts/README.md](../contracts/README.md#tablet-controller--gateway). The app keeps the screen
on and closes its link when it leaves the screen, so a feeding machine stops when nobody holds the
controller.
