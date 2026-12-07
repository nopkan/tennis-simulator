# Drop Shot Controller (Android tablet app)

The player's controller. It finds the Drop Shot PC on the Wi-Fi, pairs once with the PIN shown on
the projector, then:

- picks the game (tiles from the PC) and the language (EN / ไทย / 中文; the projector follows),
- drives the PUSUN ball machine through the PC: mode, DIR pad, START / STOP, ARM (with a
  confirm), frequency, speed, spin, plus a STOP button in the top bar whenever it feeds,
- shows the buttons the active game declares in its `game.yaml` (`controller:`), e.g. Practice's
  **Demo shot** and **Reset stats**.

It shows no game information. Speed, flight, landing and stats are on the projector.

| | |
|---|---|
| Package | `com.dropshot.controller`, min Android 8.0 (API 26), target API 35 |
| Stack | Kotlin, Jetpack Compose (Material 3), OkHttp (REST + WebSocket); no other libraries |
| PC API | `http://<pc>:8780` ([contracts/README.md](../../contracts/README.md#tablet-controller--gateway)), API version `API_VERSION` in `Logic.kt` |
| Player text | the PC's catalog (`GET /api/i18n/<lang>`); `platform/i18n/*.json` is bundled for the screens before pairing |
| Launcher icon | Codex's `DropShot/UI/AppIcon.png`, copied at build time |

## Build

Needs Android Studio (JDK + Android SDK): `winget install Google.AndroidStudio`, open it once and
finish the setup wizard. Then, from the repository root:

```powershell
.\scripts\build-controller-apk.ps1 -Test
```

The APK lands in `data\downloads\DropShotController.apk`, which the PC's install page offers to
tablets (scan the QR on the projector). It is signed with this PC's debug key, so a rebuild on the
same PC installs over the old app (decision 25). You can also open this folder in Android Studio
and press Run with the tablet on USB debugging.

## Behaviour worth knowing

- **Heartbeat:** `{"op":"hb"}` every second on the WebSocket. If the last tablet stops (Wi-Fi lost,
  app closed, screen off) while the machine feeds, the PC sends STOP after 4 s.
- **Leaving the screen closes the link** (`MainActivity.onStop`), so the rule above also covers
  "the coach switched apps". The screen is kept on while the app is in front.
- **Finding the PC:** probes `GET /api/discover` on every address of the tablet's own /24 (48 at a
  time, ~2–4 s). If the Wi-Fi isolates clients, type the address shown on the projector.
- **Tokens** are stored per PC (`token@host:port`). "Change PC" keeps them, so coming back needs no
  PIN. A token revoked on the dashboard sends the app back to the PIN screen.
- Cleartext HTTP is allowed (`network_security_config.xml`): the PC is on the local Wi-Fi and has
  no certificate. The token travels in the `Authorization` header, never in a URL.

## Layout

```text
app/src/main/java/com/dropshot/controller/
  MainActivity.kt          full screen, keep screen on, deep link dropshot://pair, pause/resume
  ControllerViewModel.kt   discovery, pairing, bootstrap, WebSocket + heartbeat, commands
  Network.kt               REST client, discovery scan
  Model.kt                 JSON -> models
  Logic.kt                 pure logic (PUSUN ranges, address parsing, subnet scan, catalog); unit-tested
  ui/Common.kt             palette (same as the projector), buttons, dialogs, language switch
  ui/Screens.kt            connect, pair, home, game screens
  ui/MachinePanel.kt       the PUSUN panel
app/src/test/...           JVM unit tests for Logic.kt
```
