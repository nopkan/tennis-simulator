# PUSUN Smart Pro BLE protocol (reverse-engineered)

> **Not vendor documented. Not yet bench-tested by Drop Shot.** Every frame below was read from
> the vendor Android app's decompiled source. Code in `services/machine/src/dropshot_machine/protocol.py`
> reproduces these bytes exactly, and `services/machine/tests/test_protocol.py` pins each builder.
> The master context (§13) says to keep preset-only operation (Level A) working, and to treat this
> as Level B only after the bench test below passes.

## Source

The vendor app is `com.pusun.pusuntennis`, decompiled in the `pusunapp` repository on this PC
(`Desktop\pusunapp`):

- `pusuntennis-jadx/sources/com/pusun/pusuntennis/MainActivitys7New.java` — the activity the
  vendor app opens for `PA8*` machines and the one Drop Shot's patched V8–V12 builds modify.
- `pusuntennis-jadx/sources/com/pusun/pusuntennis/utils/BLEServiceParameters.java` — UUIDs.
- `v12-java-src/.../v9/V9Controller.java` — Drop Shot's patched UI layer. It sends no frames of its
  own and calls into the vendor activity.

Line numbers below refer to `MainActivitys7New.java`.

## Link

| Item | Value | Source |
|---|---|---|
| Advertised name | `PA8xxxxxx` (also `PT7*`, `PT8*` families) | activity routing, `MainActivity5/7.java` |
| Service | `0000fff0-0000-1000-8000-00805f9b34fb` | `BLEServiceParameters` |
| Write characteristic | `0000fff2-…` | `BLEServiceParameters` |
| Notify characteristic | `0000fff1-…` | `BLEServiceParameters` |
| Write spacing | vendor bursts 5–50 ms apart; we enforce ≥ 40 ms | `config/machine.yaml` |

## Frame

```text
AA  CMD  b2 b3 b4 b5 b6 b7  CHK  A5
```

`CHK` is usually `CMD ^ b2 ^ … ^ b7`. Some vendor frames use a fixed byte instead (marked
**fixed**). We send the vendor's byte, not the computed XOR.

## Commands Drop Shot sends

| Action | Bytes | Notes | Line |
|---|---|---|---|
| frequency level 1–10 | `AA 61 ff 00 00 00 00 00 XOR A5` | `ff` = 88,78,68,58,48,38,33,28,23,18 (`frequentNums`) | 343, 1460 |
| speed level 1–13 | `AA 63 vv 00 00 00 00 00 XOR A5` | `vv` = 45…105 step 5 (`veloNums`); UI labels 20…140 (`veloTins`) | 344–345, 1667 |
| spin 0 | `AA 62 00 00 00 00 00 00 62 A5` | | 1552 |
| spin +1…+6 | `AA 62 01 (n*5) 00 00 00 00 XOR A5` | | 1547 |
| spin −1…−6 | `AA 62 02 (n*5) 00 00 00 00 XOR A5` | | 1538 |
| aim | `AA 6C lrH lrL udH udL 00 00 01 A5` | **fixed** 0x01; lr 210–2370, ud 500–4500 | 1217 |
| apply | `AA 66 00 00 00 00 00 00 67 A5` | **fixed** 0x67; vendor sends it after most changes | 681 |
| query battery | `AA 67 00 00 00 00 00 00 67 A5` | | 3645 |
| **start feeding** | `AA 6A vv 00 00 00 00 00 6F A5` | **fixed** 0x6F; `vv` = 06 if BLE name chars [3:9] < 650101, else 08 | 3371–3374 |
| **stop** | `AA 6B 00 00 00 00 00 00 6B A5` | | 3398 |

After start, Drop Shot sends `apply`, as the vendor app does about 40 ms later (line 3381).

## Vendor frames Drop Shot does not send yet

| Bytes | What the vendor app does | Line |
|---|---|---|
| `AA 6D 01..06 …` | uploads a 6-frame drill program before start (varispin drills) | 3335–3365 |
| `AA 01..N …`, `AA (36+i) …` | uploads point tables (aim/speed/spin per ball) | 2457, 2510, 3222 |
| `AA 64 09 42 00 D2 00 00 01 A5` | sent on connect; left/right range 2370 / 210 | 2817 |
| `AA 65 03 E8 02 BC 00 00 01 A5` | sent on connect; up/down range values 1000 / 700 | 2823 |
| `AA 70 03 16 05 0C 01 00 01 A5`, `AA 71 00 …` | "change point" / "get" buttons | 1435, 1441 |

**Open question:** in the vendor app, `AA 6A` always follows a `0x6D` program upload. Whether
`AA 6A` on its own starts feeding with the current speed/frequency/spin/aim is **unknown**.
Bench step 6 answers this.

## Notifications (FFF1)

| Byte 1 | Meaning | Byte 2 |
|---|---|---|
| `0x03` | battery | raw level |
| `0x5E` | fault | 1 wheel jam, 2 gate jam, 3 out of balls |
| `0x30` | debug | – |

## Bench test (do this before any player uses machine control)

Safety first: nobody in front of the machine, ball path into a net, an operator at the machine's
own power switch, and the hopper loaded with only 5 balls.

1. Power on the machine and close the vendor app on every phone. BLE allows one central.
2. In `config/machine.yaml`, set `backend: ble`. Run `.\scripts\dropshot.ps1 up` and open
   http://127.0.0.1:8700/ . Click **Scan BLE** and note the `PA8…` name and address. Put the address
   in `ble.address` so the platform never connects to a neighbour's machine.
3. Choose the machine in the list and click **Connect**. The status should show *connected* and a
   battery value, and `data\logs\machine.log` shows `STOP sent (connect)`.
4. Without arming, press **Start feeding**. It must be refused with "not armed".
5. Set speed 1, frequency 1 and spin 0 from the dashboard. Check that the machine's own display or
   behaviour follows.
6. Click **Arm**, then **Start feeding**. Write down what happens: feeds / nothing / error.
   - Feeds: start works without a program upload. Record the observed interval and speed.
   - Nothing: the machine needs the `0x6D` program upload first. Tell Claude; this is the next
     protocol task.
7. Press **STOP MACHINE**. Feeding must stop within one ball.
8. Arm and start again, then stop the platform with Ctrl+C. Feeding must stop (STOP on shutdown).
9. Arm and start again, then switch the machine's power off. The status must show
   disconnected and disarmed.
10. Record the results (machine name, firmware variant byte, each step pass/fail) in this file under
    "Bench results".

## Bench results

_None yet._
