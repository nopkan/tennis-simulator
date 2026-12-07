# Windows setup (facility PC)

Target machine: Windows 11 Pro and an NVIDIA RTX 5060 Ti 16 GB (master context §4).

## Automated

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

The script can be re-run at any time. It installs the following with winget when missing, then
runs `dropshot setup` (all venvs) and `dropshot doctor`.

| Tool | winget id | Why |
|---|---|---|
| Git | `Git.Git` | source control |
| uv | `astral-sh.uv` | Python + per-service venvs (installs Python 3.12 itself) |
| NATS Server | `NATSAuthors.NATSServer` | local message bus |
| Node.js LTS | `OpenJS.NodeJS.LTS` | tooling (optional) |
| Blender | `BlenderFoundation.Blender` | art pipeline (Codex) |
| Unity Hub | `Unity.UnityHub` | Unity licence + editor management |
| Android Studio | `Google.AndroidStudio` | builds the tablet app (install it yourself; see step 7) |

Use `-SkipApps` to install only the Python side.

## Manual steps (need you)

1. **NVIDIA driver:** keep the Studio or Game Ready driver current. `nvidia-smi` must work. The
   inference service uses PyTorch cu132 wheels, so no separate CUDA Toolkit install is needed.
2. **Unity licence:** open Unity Hub, sign in, and activate a Personal licence (accept Unity's
   terms yourself). The editor **6000.3.30f1** is installed at
   `C:\Program Files\Unity\Hub\Editor\6000.3.30f1`. In Hub, choose *Add project from disk* and pick
   `unity\DropShotHost`. The first open imports packages and creates `.meta` files. Commit those.
3. **Codex:** install the OpenAI Codex app and sign in once. `dropshot doctor` finds its bundled CLI.
4. **Hikrobot cameras (when they arrive):** download the MVS SDK from Hikrobot. It is not
   redistributable, so it is not in this repository. Install it, then set `source: hikrobot` in
   `config/cameras.yaml`.
5. **PUSUN machine:** follow the bench test in [pusun-ble-protocol.md](pusun-ble-protocol.md)
   before you switch `config/machine.yaml` to `backend: ble`.
6. **Site geometry:** copy `config/room.example.yaml` to `config/room.yaml` and enter the measured
   screen and room values. Copy `config/cameras.example.yaml` to `config/cameras.yaml`. Both copies
   are gitignored, because they are site data.
7. **Android tablet (controller app):** the tablet runs the Drop Shot Controller app (APK) and talks
   to the PC on the LAN, port 8780.
   1. Build tools, once: `winget install Google.AndroidStudio` in your own PowerShell, then open
      Android Studio and finish its setup wizard (it installs the Android SDK; you accept Google's
      licences). Without the wizard, put the SDK in `C:\Android\Sdk`: unzip Google's command-line
      tools to `C:\Android\Sdk\cmdline-tools\latest`, then with `JAVA_HOME` set to Android
      Studio's `jbr`, run `sdkmanager --sdk_root=C:\Android\Sdk "platforms;android-37.0"
      "build-tools;36.0.0" "platform-tools"` and accept the licence. The build script finds
      either location. If the wizard asks for an SDK location, you can point it at
      `C:\Android\Sdk`. The app builds with Gradle 9.9 (wrapper) and Android Gradle plugin 9.5 on
      Android Studio's bundled JDK 25.
   2. Build the APK (the first build downloads Gradle and the libraries):

      ```powershell
      .\scripts\build-controller-apk.ps1
      ```

   3. Windows Firewall blocks the tablet until you allow it. In an **administrator** PowerShell, on
      a network set to *Private*:

      ```powershell
      New-NetFirewallRule -DisplayName "Drop Shot controller" -Direction Inbound -Protocol TCP -LocalPort 8780 -Profile Private -Action Allow
      ```

   4. Put the tablet on the same Wi-Fi and start the platform. Scan the QR code on the projector
      home screen (or the dashboard's *Tablet controller* panel) with the tablet camera: the page
      offers **Download the app (APK)**; allow Chrome to install apps when Android asks. Then tap
      **Open the app**; it pairs with the PIN in one step. Without the QR, open the app, pick the PC
      it finds (or type the address shown on the projector) and enter the 6-digit PIN.
      A tablet on USB debugging can also install it with
      `adb install -r data\downloads\DropShotController.apk`.
   5. Pair once per tablet; remove lost tablets on the dashboard. Close the PUSUN vendor app on the
      tablet: the machine accepts only one Bluetooth connection, and the PC needs it.

## Verify

```powershell
.\scripts\dropshot.ps1 doctor
```

```powershell
.\scripts\test-all.ps1
```

```powershell
.\scripts\dropshot.ps1 up
```

Then, in the tablet app, pick **Practice Mode** and tap **Demo shot**: the projector (Unity) shows
the speed, the flight and the landing. Without a tablet, the operator dashboard
(http://127.0.0.1:8700/) can start the game and fire synthetic shots.

## Notes

- **Run installs from your own terminal, not from the Claude desktop app.** Claude's desktop app
  is a packaged (MSIX) app. Anything its shell writes under `AppData` (for example uv-managed
  Python) goes into Claude's private cache and is invisible to the rest of Windows. If
  `dropshot doctor` shows `No Python at ...AppData\Roaming\uv\python\...`, run
  `scripts\setup.ps1` (or just `uv python install`, with the version from `.python-version`) in
  a normal PowerShell window. The venvs then work everywhere without being rebuilt.
- Everything binds to 127.0.0.1 except the tablet controller API (`controller.port`, 8780), which
  must be reachable from the tablet. It serves only the install page, pairing and player controls;
  the operator API stays on 127.0.0.1. If Windows prompts for Python, choose *Private* only. Set
  `controller.enabled: false` in `config/platform.yaml` to close the LAN port entirely.
- Logs: `data\logs\<service>.log`, plus `data\logs\<service>.manual.log` when a service runs by itself.
- Run a single service by itself while debugging:
  `services\vision\.venv\Scripts\python.exe -m dropshot_vision`. It needs NATS running.
