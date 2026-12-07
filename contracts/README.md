# Contracts

The source of truth is `platform/python/src/dropshot_platform/events.py` (pydantic). The JSON
Schemas in `schemas/` are generated with `dropshot schemas`, so do not edit them by hand. The
Unity mirror is `platform/unity/com.dropshot.core/Runtime/Contracts.cs`.

Every event carries `schema_version`, `event_id`, `source` and `ts_utc`. Receivers ignore unknown
fields, so adding a field is backward compatible. Removing or renaming one needs a
`schema_version` bump.

## NATS subjects

| Subject | Event (schema) | Producer → consumer | Delivery |
|---|---|---|---|
| `vision.track.update` | `track.update` | vision → gateway → Unity (UDP 51001) | disposable, high rate |
| `vision.shot.handoff` | `shot.handoff` | vision → games, gateway → Unity (WS) | one per shot; dedupe by `shot_id` |
| `machine.command` | `machine.command` → `machine.ack` | gateway / game → machine | request/reply |
| `machine.status` | `machine.status` | machine → all | on every change + heartbeat |
| `session.control` | `session.control` | gateway, Unity → all | start / pause / resume / end |
| `game.<id>.state` | `game.state` | game service → gateway → Unity | on change |
| `game.<id>.result` | `game.shot_result` | Unity → game service | one per shot; dedupe by `shot_id` |
| `game.<id>.<name>` | free-form | Unity ↔ game service | game-specific |
| `platform.health.<service>` | `platform.health` | every service → gateway | every 2 s |
| `platform.games.control` | `platform.games.control` | gateway → supervisor | start/stop a game |
| `platform.games.active` | `platform.games.active` | supervisor → all | on change + every 5 s |
| `platform.ui.state` | `platform.ui.state` | gateway → Unity, tablets | language, tablets connected, controller URL, pairing PIN (PIN never sent to tablets) |
| `platform.shutdown` | `{reason}` | supervisor → services | exit cleanly (machine sends STOP) |
| `platform.supervisor.stop` | `{reason}` | `dropshot down` → supervisor | stop everything |
| `inference.<model>` | plugin-defined JSON | any → inference | request/reply |

## Unity ↔ gateway

WebSocket `ws://127.0.0.1:8700/ws/unity`. Every message is `{"subject": ..., "data": ...}`.

On connect, the gateway sends `platform.hello` with `active_game`, `unity_package`, `session_id`,
`udp_track_port`, the room geometry (`room`), the UI state (`ui`, a `platform.ui.state`) and the
player games (`games`: `id`, `name`, `order`, `tile`, `active`). After that it forwards
`vision.shot.handoff`, `machine.status`, `platform.games.active`, `platform.ui.state`,
`session.control` and `game.>`. `machine.ack` comes only as the reply to a `machine` op.

UI text for every language: `GET http://127.0.0.1:8700/api/i18n/<en|th|zh>` returns one flat
catalog (platform keys plus `game.<id>.<key>` from `games/<id>/i18n/`).

Unity sends:

| Op | Shape | Allowed |
|---|---|---|
| publish | `{"op":"publish","subject":"game.<id>.result","data":{...}}` | only `game.*` and `session.control` (else `platform.error`) |
| machine | `{"op":"machine","data":<machine.command>}` | goes through all machine safety checks; reply `machine.ack` |
| tracks | `{"op":"tracks","enabled":true}` | also stream `track.update` over the WebSocket (debug) |

UDP `127.0.0.1:51001` carries one JSON `track.update` per datagram.

## Tablet controller ↔ gateway

The Android tablet runs the **Drop Shot Controller** app (`apps/controller-android`, API version
1). It is a controller only: game, language, ball machine. The PC drives the projector, which
shows all the information. The gateway serves the app's API on `http://<pc-lan-ip>:8780/` (the
only LAN listener).

- Public: `GET /api/discover` → `{"app":"dropshot","api":1,"name","pairing","port"}` (the app scans
  the Wi-Fi for it), `GET /` (install page: APK download + "Open the app" link),
  `GET /download/DropShotController.apk`, `GET /api/i18n/<lang>`, `GET /art/shared/...`,
  `GET /art/games/<id>/...` (tiles).
- Pairing: `POST /api/pair {"pin","name"}` → `{"device_id","token"}`. The 6-digit PIN is shown on
  the projector home screen and the operator dashboard; it expires after `pin_ttl_s` and pairs one
  tablet. 5 wrong PINs in 60 s lock that address for 60 s. Afterwards every call sends
  `Authorization: Bearer <token>`, the WebSocket too (`?token=` also works).
  The projector's QR opens the install page with `#pin=` in the fragment; its "Open the app" link
  is `dropshot://pair?host=<pc>&port=8780&pin=<pin>`.
- `GET /api/bootstrap` → `api`, `ui`, `games` (each with `controls`: `machine_panel`, `demo_shot`,
  `actions: [{id, label_key, confirm}]` from `game.yaml`), `active_game`, `session_id`, `machine`,
  `vision.synthetic`.
- `POST /api/ui {"language"}`, `POST /api/games/<id>/start`, `POST /api/games/stop`.
- `POST /api/games/<id>/actions/<action>`: only for the active game. `demo_shot` is handled by the
  gateway (synthetic vision only; the game may suggest the shot with `GET /demo-shot`). Any other
  action must be listed in the game's `controller.actions` and is forwarded to the game service
  as `POST /actions/<action>`.
- `GET /api/machine/status`, `POST /api/machine/{connect|arm|disarm|clear-fault}`,
  `POST /api/machine/command <machine.command>` (start, stop, set_speed, set_frequency, set_spin,
  aim, query_power). These are REST calls to the machine service, with the same checks as the
  dashboard; `start` still needs ARM.
- `WS /ws`: `controller.hello` (same as bootstrap), then `machine.status`, `platform.games.active`,
  `platform.ui.state` (without PIN) and `session.control`. No `game.*`: shot data goes to the
  projector only. The app sends `{"op":"hb"}` every second and closes the socket when it leaves the
  screen. When the last tablet is silent for `heartbeat_timeout_s` (or closes) while the machine is
  feeding, the gateway sends STOP.

## Machine commands

`action`: `start` (current settings; needs operator arm), `stop` (always allowed),
`set_speed` (`level` 1–13), `set_frequency` (`level` 1–10), `set_spin` (`spin` −6…6),
`aim` (`aim_lr` 210–2370, `aim_ud` 500–4500), `query_power`. `requested_by` must be the active
game's id for bus requests.
