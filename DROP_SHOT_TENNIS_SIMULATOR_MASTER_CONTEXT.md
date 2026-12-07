# DROP SHOT — Tennis Simulator

## Master project context and implementation specification for Claude Code

**Context consolidated:** 7 December 2026  
**Project:** Drop Shot Tennis Simulator, Bangkok, Thailand  
**Target platform:** Local Windows 11 workstation, industrial camera vision and Unity 3D projection  
**Purpose:** This document is the handoff for building the application. It combines the recovered discussions from the original **Build Tennis Simulator** conversation (starting 16 November 2026), subsequent recovery and procurement discussions, and related implementation decisions through early December. It also provides a proposed engineering specification where the original conversations did not settle details.

> IMPORTANT: Do not treat this document as evidence that hardware has been delivered, APIs are available, or algorithms have already been implemented. The PC has been acquired; the latest camera configuration is a proposed procurement/quote, with two cameras intended for the initial build. No existing source repository or verified working simulator code was recovered. Inspect the actual repository before creating or changing files.

### Requirement status legend

- **CONFIRMED** — directly stated project facts or decisions recovered from the conversations.
- **PREFERRED** — latest direction or earlier recommended approach; verify in practice.
- **PROPOSED** — new implementation guidance for Claude, not a historical commitment.
- **TBD** — missing, unverified, or dependent on measurements, supplier documentation or testing.

## 1. Executive summary

**CONFIRMED:** Drop Shot operates an indoor automated tennis practice facility. The next project is a real-ball, projector-based tennis simulator. The user hits an actual tennis ball with a normal racket. Synchronized industrial cameras measure the ball in three dimensions. A local vision service estimates the trajectory, speed and direction. Unity renders a virtual tennis court, where the simulated continuation of the real shot travels beyond the projection screen and can interact with a virtual opponent or training target.

The system should ultimately support realistic rallies, training exercises, scoring, session analytics and rankings. The existing PUSUN Smart Pro ball machine is intended to provide the real ball feed. Its programmatic control interface is not verified, so the first usable version must operate without direct machine control.

**Latest preferred approach:** Use two synchronized cameras first, validate tracking and screen impact, then add two more cameras only when test results justify the cost or coverage improvement. Avoid buying four cameras before proving the stereo tracking architecture.

**Critical design idea:** The screen is a physical boundary between the real room and the virtual court. A real ball hitting that screen should appear to continue naturally into the virtual space. The initial launch estimate can be computed before impact, but the visible handoff should align with the actual impact position and timestamp when possible. Early-flight prediction is also a useful alternative or fallback.

This is primarily a real-time physics, computer vision and game-engine application, not a generative AI application. Use AI-based object detection only if conventional computer vision is inadequate. A local LLM is a separate optional workload on the same computer, not a requirement for tracking or gameplay.

## 2. Project history and key decisions

| Period | Recovered decision or discussion | Status |
|---|---|---|
| 16 Nov 2026 | Original concept: 3D ball tracking, virtual opponent, Unity projection, synchronization with PUSUN, hardware/software development | Confirmed |
| 16–17 Nov | Compared embedded systems/Mac mini/Windows RTX PC; initial PC budget around THB 50,000 | Historical; superseded by purchase |
| Nov | Considered ELP OV9281, Arducam B0332 and industrial global-shutter cameras; hardware sync emphasized | Historical alternatives |
| Late Nov | Industrial cameras around 240 FPS considered; four cameras originally planned | Preferred architecture for later expansion |
| 29 Nov | Ryzen 5 7500F + RTX 5060 Ti 16 GB + 32 GB DDR5 workstation acquired | Confirmed |
| 30 Nov–1 Dec | Reviewed industrial camera/lens/cable quotation; checked mono versus color, hardware trigger, supplier support | Quoted, not proof of purchase |
| 1 Dec | Latest simulator room geometry 6.5 × 13 × 4 m; player ~10 m from screen | Confirmed approximate dimensions |
| 1 Dec | Two-camera stereo first, with option to expand to four; considered rear-facing-toward-screen layout and a closer-to-screen layout | Preferred; placement TBD |
| 1 Dec | Two approaches discussed: actual screen-impact continuation versus simulation from early flight. Latest recovered direction favors physical screen handoff | Preferred, not fully validated |
| 2 Dec | Windows 11 remote access using Tailscale discussed; HDMI display dropout under heavy GPU/LLM load reported | Confirmed discussion/observed issue |
| 7 Dec | This consolidated master specification created for Claude Code | Current handoff |

## 3. Site and physical room

### 3.1 Latest simulator room dimensions

| Item | Value | Status |
|---|---:|---|
| Internal width | 6.5 m | Confirmed approximate |
| Internal length | 13.0 m | Confirmed approximate |
| Internal height | 4.0 m | Confirmed approximate |
| Player baseline distance from impact screen | ~10 m | Confirmed approximate |
| Player distance from rear wall | ~1–2 m, as discussed | Approximate; survey required |
| Projector throw distance considered | ~12 m | Approximate; final model and mount TBD |
| Impact screen active width and height | Not yet confirmed | TBD |
| Impact screen material, tension and deformation | Not yet confirmed | TBD |
| Camera mount coordinates | Candidate layouts in section 6 | TBD |

The dimensions do not close perfectly: a baseline at 10 m in a 13 m room leaves 3 m to the nominal rear boundary, whereas the discussion also mentions 1–2 m behind the player. There may be a screen setback, player position different from the baseline, or another usable-space constraint. Do not silently reconcile these numbers. Measure the actual active screen plane, baseline, rear wall and available camera mounting positions before calibration.

An earlier description of the existing Drop Shot room was approximately 13 × 8 m. Do **not** use that older width for this simulator design. A separate facility expansion concept has larger proposed Auto Tennis rooms; that concept is not the current simulator's calibration geometry.

### 3.2 Local room coordinate system — proposed convention

Use meters and a right-handed room coordinate system, named `RoomXYZ`:

- `X`: left to right as viewed by a player facing the screen, range approximately 0–6.5 m.
- `Y`: longitudinal distance **away from the screen**, range approximately 0–13 m.
- `Z`: height above the floor, range approximately 0–4 m.
- Nominal screen plane: `Y = 0` (actual fitted plane preferred).
- Player nominal position: around `(3.25, 10.0, 0)` at floor level.
- Center of screen horizontally: `X = 3.25`, subject to measured screen geometry.
- A normal outgoing shot moves toward the screen, so its room longitudinal velocity is negative (`vY < 0`).
- Gravity vector in this convention: `(0, 0, -9.81) m/s²`.

The camera coordinate systems, room coordinates and Unity world coordinates must be explicitly transformed, never mixed. For a Unity scene using X right, Y up and Z forward into the projected virtual court, one simple mapping for points is `(X - screen_center_X, Z - floor_Z, -Y)` plus a configured scene offset. For vectors, `(vX, vZ, -vY)`. Apply any axis/handedness transformation explicitly and test left/right direction, gravity, camera pose, floor and screen alignment. The Unity coordinate transform must not be hardcoded in detection code.

## 4. Confirmed workstation and deployment environment

### 4.1 Purchased PC

| Part | Recovered specification |
|---|---|
| CPU | AMD Ryzen 5 7500F, 6 cores / 12 threads |
| GPU | ASUS Dual GeForce RTX 5060 Ti 16 GB OC |
| RAM | Corsair Vengeance DDR5-6000, 32 GB |
| Motherboard | MSI B650M Gaming WiFi (exact suffix/revision verify from receipt) |
| Storage | Kingston NV3 1 TB NVMe SSD |
| PSU | Thermaltake BX1 750 W |
| CPU cooling | ID-Cooling Frozn A620 |
| Case | Thermaltake Versa H16 (verify exact variant) |
| OS | Windows 11 target environment |
| Reported total | Approximately THB 58,360–59,870 |

The original budget was THB 50,000 or less, but the actual purchased configuration exceeded it. Build for the purchased hardware rather than the original budget. The 16 GB GPU is useful for Unity and optional neural detection, but frame acquisition and OpenCV geometry should not require the entire GPU.

### 4.2 Deployment constraints

- The simulator must be able to run locally even if the internet is unavailable.
- Prefer a dedicated fullscreen projector output plus a separate technician/operator view where hardware permits.
- The user uses macOS and Tailscale for remote administration; Windows remote access is desired. Use remote access only for maintenance, not in the latency-sensitive tracking path.
- The user reported HDMI output dropping during heavy local GPU/LLM usage. Do not assume this is a software bug: investigate cable, display mode, driver stability, temperature, power and GPU load separately. Do not run heavy Ollama/LLM jobs during live simulator operation until stable concurrency has been proven.
- Use NVIDIA drivers compatible with the selected Unity/CUDA/PyTorch versions; record exact installed versions. RTX 50-series compatibility must be tested rather than assuming an old CUDA binary works.
- Camera USB throughput, controller topology, dropped frames and SSD write rate are important. Multiple USB sockets do not necessarily mean separate USB host controllers.
- Use a UPS and automatic service recovery if suitable for production; hardware protection and emergency stop remain separate from application reliability.

### 4.3 Other workload on the same PC (not part of simulator MVP)

The user also explored local LLMs using Ollama (`http://localhost:11434`) for Thai PII redaction, with Qwen/Gemma/Typhoon model candidates. Keep that workload independent. The simulator does not need an LLM to detect a tennis ball, triangulate, simulate ball physics or score a match.

## 5. Camera procurement and hardware

### 5.1 Latest industrial camera quotation (1 December 2026)

**Preferred current candidate: Hikrobot MV-CS016-10UM**

| Specification | Recovered value |
|---|---|
| Manufacturer/model | Hikrobot MV-CS016-10UM |
| Sensor | 1/2.9-inch CMOS, monochrome, global shutter |
| Resolution | 1440 × 1080 pixels (~1.6 MP) |
| Maximum advertised frame rate | 249.1 FPS (verify conditions) |
| Interface | USB 3.0 |
| Lens mount | C-mount configuration in quotation |
| Trigger | Hardware trigger supported in reviewed specification; pinout/electrical details TBD |
| SDK | Hikrobot MVS / Machine Vision SDK expected |
| Color | Monochrome, not RGB/color |

**Lens quoted:** `SV-0420MM-5MP`, 4 mm, F2.0, 5 MP, C-mount. An earlier message referred to an AZURE-0420MM lens; use the actual vendor quotation/label for the final model. A 4 mm focal length was preferred over 6 mm for broader coverage. Actual horizontal/vertical FOV, distortion, aperture setting and focus must be measured with the supplied camera and lens. The earlier approximate horizontal FOV of 64° is not a calibration constant.

**Cable quoted:** `MV-ACU3-MBMs-AM-SF-10m`, 10 m USB 3.0 super-flex cable, screw-lock Micro-B male to USB-A male. Earlier discussions described optical/AOC cables; the recovered datasheet identifies the super-flex data cable model but does not establish its internal optical construction. Verify with supplier rather than calling it an AOC by assumption.

Recovered cable family details:

- Model family `MV-ACU3-MBMs-AM-SF`.
- 3/5/7/10/15/20 m variants; the quote uses 10 m.
- Approx. 4.8 mm outer diameter, TPU jacket.
- 5 VDC maximum specification as recovered; operating range –20 °C to 80 °C.
- RoHS/UL cited; approximately 5,000 connector cycles in recovered datasheet.
- Confirm supported bandwidth, camera power, exact host/device orientation, USB controller compatibility and long-run reliability.

### 5.2 Quantities and historical quotation prices

| Item | Phase 1 | Phase 2 total |
|---|---:|---:|
| MV-CS016-10UM camera | 2 | 4 |
| 4 mm C-mount lens | 2 | 4 |
| 10 m USB 3.0 cable | 2 | 4 |
| Mounts and safety tethers | 2 | 4 |
| Trigger wiring/distribution | 2-camera circuit | 4-camera circuit |

Recovered prior quote `imRN2612-Q003A.pdf` dated 1 December 2026:

- Four camera/lens/cable sets: **THB 100,109.20 including VAT** (as recorded in the earlier discussion).
- Two-set equivalent: **THB 50,054.60 including VAT**, obtained by dividing the four-set total in half; not a confirmed separate supplier invoice.
- A prior discussion mentioned THB 11,770 per camera including VAT, THB 4,890 per lens and THB 7,500 per cable. These line-level figures do not reconcile perfectly with the latest total and may be from different quote revisions or VAT bases. Do not use them to generate a definitive purchase order.
- A previous quote discussion mentioned 4–6 weeks delivery and a 1-year warranty; reconfirm with vendor.
- Trigger cables, brackets, additional controllers, lighting, projector, screen and installation may be separate costs.

The PC has been purchased. Camera delivery and final order status have not been verified. Software work must begin with simulated/replayed input and then use the real cameras once available.

### 5.3 Earlier lower-cost alternatives (historical, not selected)

- ELP OV9281 global-shutter camera: investigated, hardware synchronization uncertain.
- Arducam B0332 USB 2.0 camera: 1280 × 800, approximately 100 FPS, external trigger and low-distortion lens were discussed; earlier price around THB 3,185 each. Two-camera prototype originally considered with this model.
- 100 FPS was an early target. The industrial candidate supports a much higher advertised maximum. Do not constrain the entire design to 100 FPS or promise 249.1 FPS until the full acquisition system is measured.

### 5.4 Exposure, illumination and bandwidth

Global shutter prevents rolling-shutter geometric distortion but does not eliminate motion blur. Tennis balls move rapidly. For example, at 40 m/s, the ball travels 0.16 m during one 250 FPS frame interval and 0.04 m during a 1 ms exposure. Target a much shorter exposure (initial experimentation around 100–500 µs, depending on illumination and ball image size), while preserving adequate signal-to-noise. Test exposure, gain, lens aperture, lighting, background and projector flicker.

For uncompressed Mono8 at 1440 × 1080 × 249.1 FPS:

- One camera payload ≈ 387.4 MB/s (3.10 Gb/s), before USB/protocol overhead.
- Two cameras ≈ 774.8 MB/s (6.20 Gb/s).
- Four cameras ≈ 1.55 GB/s (12.4 Gb/s).

These are theoretical payload calculations, not measured throughput. Use Mono8 initially, separate host controllers where needed, and SDK ROI / reduced frame rate if necessary. ROI changes require matching calibration/coordinate transformations. Monitor frame counters, transfer errors, actual FPS and USB link speed. Do not write every full-resolution frame continuously; use short incident clips, compressed debug previews, metadata and replay samples. Plan disk space accordingly.

## 6. Camera placement and synchronization

### 6.1 Two-camera MVP — latest intended build

Two synchronized cameras are sufficient **in principle** for 3D triangulation when both can detect the same ball with suitable viewing angle, timing and calibration. They are not a guarantee of coverage throughout the room. A single camera cannot reliably recover general metric 3D position without other constraints.

The conversations considered two physical arrangements:

1. **Behind the player, left/right, pointing toward the screen.** Mount high enough to reduce body/racket occlusion, approximately 2.5–3.5 m as candidate heights. Converge toward the outgoing-ball corridor. An earlier proposal used around 4–5 m convergence and a first 1–6 m flight tracking zone relative to the player. This favors early launch estimation but makes the ball small at the distant screen.
2. **Closer to the screen, left/right, pointing into the shared flight volume.** A longitudinal separation/location near 6–7 m from the screen was discussed as an alternative to a full 12 m rear view. This may improve pre-impact measurement and impact accuracy, but might lose the first portion of the shot or create other occlusions.

**Do not finalize mounts in software.** Provide a configuration file and calibration workflow for either geometry. Run a temporary mount/FOV test with actual balls, projector and player before drilling permanent mounting holes. Optimize both common visibility and triangulation geometry; avoid cameras with nearly parallel rays or very poor overlap.

### 6.2 Earlier four-camera candidate layout

Using the room coordinate convention in section 3, a previous conceptual proposal was:

| Camera | X (m) | Y (m) | Z (m) | Suggested coverage |
|---|---:|---:|---:|---|
| C1 | 0.7 | 12.5 | 3.5 | Early/post-hit region, left side |
| C2 | 5.8 | 12.5 | 3.5 | Early/post-hit region, right side |
| C3 | 0.7 | 4.5 | 3.5 | Pre-screen region, left side |
| C4 | 5.8 | 4.5 | 3.5 | Pre-screen region, right side |

This is a historical candidate geometry, not an installed layout. The approximate 5.1 m cross-room separation is not inherently optimal; actual viewing angles and overlap matter. Aim each camera at its assigned common volume. Account for netting, lighting, projector beam, wall clearances, player movement, ball-machine position and impact protection.

The software must support N cameras and multiple valid camera subsets. In a four-camera arrangement, use at least two agreeing observations per reliable 3D measurement and use three/four when available to reject outliers. Track across overlap between zones without creating duplicate shots.

### 6.3 Trigger options and decision

Earlier discussions included all three methods:

| Method | Intended role |
|---|---|
| PC software trigger using MVS SDK | Fastest bench testing and setup; timing jitter must be measured, not assumed acceptable for stereo |
| Camera master/slave trigger | Possible production arrangement, with one camera output triggering others; validate exposure timing and electrical compatibility |
| External hardware pulse generator (Arduino was discussed) | Common trigger distributed to all cameras; potentially best deterministic timing, if electrical interface and pulse generator are suitable |

Arduino is **not mandatory**. The camera supplier indicated software control is possible. Software control of camera settings is different from simultaneous exposure synchronization. Hardware trigger is preferred for fast 3D tracking. Prior discussion mentioned `Line0` input and `Line1` output as potential camera features; these names, voltage levels, optocoupler/current requirements, connector pin assignments, pulse width and trigger edge must be verified from the actual model manual and vendor. Do not connect Arduino GPIO directly to industrial trigger pins without verifying the electrical interface. Use appropriate isolated/level-shifted distribution or an approved trigger module.

Recommended sequence:

1. Test each camera independently with MVS viewer and SDK.
2. Measure continuous free-run/soft-trigger timing and actual frame rate.
3. Configure shared hardware trigger (or validated master/slave) and identical exposure conditions.
4. Record frame ID, trigger sequence where available, device timestamp and host monotonic timestamp.
5. Pair frames by verified trigger/event sequence, not callback arrival order.
6. Quantify exposure skew with a pulsed LED or other common timing target.
7. Handle missing frames explicitly; never pair the next frame from one camera with the wrong trigger from another camera.

Example: a 40 m/s ball moves 4 cm in 1 ms. A proposed stereo timing target is <0.25 ms measured skew, with tighter timing preferred. It is an engineering target, not a confirmed camera result.

## 7. Functional product requirements

### 7.1 MVP — build this first

- Local application starts with a simulated camera source or two actual Hikrobot cameras.
- Technician can discover/configure cameras, view diagnostic frames, check frame timing and load calibration.
- Detect a moving tennis ball in each camera, associate synchronized observations and triangulate a reliable 3D position.
- Estimate ball velocity, speed and shot direction from a short measurement history.
- Distinguish outgoing player shots from incoming feeds and post-impact rebounds.
- Detect or predict the first impact with the screen and produce a single timestamped shot handoff event.
- Display a virtual tennis court in Unity, spawning a virtual ball at the screen impact location with matching velocity/direction and advancing its trajectory naturally into the projected court.
- Provide a basic free-hitting session, basic targets, valid shot counts, speed metrics and an operator status display.
- Save session data locally; allow replay/debugging without cameras.
- Never require live PUSUN control for MVP; allow manual or preset machine operation.

### 7.2 Later product features

- Virtual opponent, return placement, difficulty settings, rally mechanics.
- Target practice, speed challenge, accuracy challenge and other drills (proposed mode names, not prior committed UI designs).
- Tennis scoring and match play. Scoring rules and opponent AI behavior need product confirmation.
- Player identity, session history, shot map, personal records, leaderboards, optional bilingual English/Thai UI.
- Additional camera views and higher coverage.
- Optional PUSUN integration for adaptive feeding once supported interface and safe operation are verified.
- Optional coaching insights, pose analysis and spin estimation, but avoid claiming accurate measurements until validated.

### 7.3 Player/operator experience — proposed

Player flow: choose mode → start session → machine feed or manual feed → hit actual balls → see virtual continuation → get feedback/score → review results → end session.

Operator flow: startup checks → camera discovery → sync and calibration status → projector alignment → select mode/machine settings → supervise live play → troubleshoot with diagnostic panel → export/inspect session.

Existing Drop Shot mobile UI references discussed in related work include Book Court, My Bookings, Member & Package, Tennis Class, Coach Profile, Call, Location, Facility, Portal, and EN/ไทย. These are business UI references, **not** MVP integration commitments. Prior leaderboard references show total ball hit, active time, distance, calories, ranking, and all-time/monthly filters. Ball counts and valid shot speed can be produced from simulator measurements. Active movement/distance/calories require additional data or clearly labeled estimation; do not invent them from ball motion.

## 8. Architecture — proposed implementation baseline

```mermaid
flowchart LR
  T[Shared hardware trigger] --> C1[Camera 1]
  T --> C2[Camera 2]
  T -. expansion .-> C3[Camera 3/4]
  C1 --> A[Camera acquisition adapter]
  C2 --> A
  C3 --> A
  R[Replay / synthetic source] --> A
  A --> S[Frame synchronization]
  S --> D[2D ball detection per camera]
  D --> M[Cross-view association and triangulation]
  M --> F[3D tracking / velocity filter]
  F --> H[Screen impact and shot state machine]
  H --> B[Local event transport]
  B --> U[Unity 3D simulation / gameplay]
  U --> P[Projector]
  F --> L[Session metrics / diagnostics]
  U --> L
  Q[PUSUN preset feed] --> M
```

The PUSUN arrow represents detection of physically launched balls, not a verified machine data connection.

### 8.1 Technology direction

| Layer | Recommended starting point |
|---|---|
| Industrial camera acquisition | Hikrobot MVS SDK; Python wrapper/ctypes initially if supported, native C++ acquisition if throughput or SDK integration demands it |
| Vision service | Python 3.11/3.12 after SDK compatibility check; OpenCV, NumPy, SciPy; PySide or lightweight diagnostics optional |
| Camera geometry | OpenCV calibration, stereo geometry, multi-view triangulation and reprojection validation |
| Detection | Classical motion/blob segmentation first; optional GPU detector using compatible PyTorch/TensorRT later |
| Tracking | Robust short-window fitting plus Kalman/extended Kalman filter as appropriate |
| Game engine | Unity 3D, C#; choose a supported LTS version and lock it in the project |
| Local transport | UDP for high-rate disposable tracking updates; reliable local TCP/WebSocket or equivalent for one-off shot/session/control events, or use explicit ack/dedup on a single transport |
| Persistence | SQLite local database and structured logs; export CSV/JSON for analysis |
| Testing | pytest for vision/math; Unity Test Framework for EditMode/PlayMode; replay fixtures and synthetic trajectories |
| Optional later | Native C++ hot path, shared memory/Protobuf if profiling justifies complexity |

Python vs C++ is not a product restriction. Use a modular adapter so the higher-level service can survive a change in acquisition implementation. Avoid premature TensorRT, microservices, cloud dependencies and expensive object detectors before recording baseline performance. Do not transmit full camera images to Unity at high FPS.

### 8.2 Proposed repository structure

```text
drop-shot-tennis-simulator/
  README.md
  AGENTS.md
  docs/
    master-context.md
    architecture.md
    calibration.md
    hardware-setup.md
    protocol.md
    test-plan.md
    decision-log.md
  config/
    room.example.yaml
    cameras.example.yaml
    simulator.example.yaml
  vision/
    pyproject.toml
    src/dropshot_vision/
      acquisition/       # Hikrobot, replay and synthetic adapters
      synchronization/   # trigger grouping, frame counters
      calibration/       # intrinsics, extrinsics, screen plane
      detection/         # 2D candidates and confidence
      triangulation/     # multi-view geometry and rejection
      tracking/          # trajectory estimation and IDs
      events/            # impact, feed and shot state machine
      transport/         # versioned local protocol
      telemetry/         # FPS, latency, diagnostics
      app.py
    tests/
  unity/
    DropShotSimulator/
      Assets/
        Scenes/
        Scripts/
          Networking/
          Physics/
          Gameplay/
          UI/
          Diagnostics/
        Tests/
      Packages/
      ProjectSettings/
  tools/
    calibration/
    replay/
    diagnostics/
  data/                  # gitignored local recordings/calibration/session data
  scripts/               # setup and startup for Windows
```

Do not overwrite a pre-existing repo structure blindly. If the user already has code, inspect it first and adapt these boundaries to the existing conventions. Do not commit vendor SDK binaries, credentials, personal session recordings or large datasets without checking licensing and privacy.

## 9. Calibration and measurement workflow

### 9.1 Camera intrinsics

Calibrate every physical camera/lens combination at the actual working focus, resolution and ROI. Use a measured chessboard or ChArUco target with known square size in meters; capture varied positions, tilts and depths across the field of view. Do not use one calibration copied to all cameras even when models are identical.

Persist:

- Camera serial, lens model, image width/height, ROI, pixel format, focus/aperture notes.
- Intrinsic matrix `K`, distortion coefficients, camera model and calibration method.
- Per-view and total reprojection errors, calibration date, dataset ID and quality checks.
- Extrinsic transform from room coordinates to camera coordinates, including explicit translation units and rotation convention.

### 9.2 Multi-camera extrinsics and physical room registration

Use a common calibration target observed by the cameras or a surveyed series of known 3D control points. Estimate each pose in the same room coordinate frame. Validate triangulation using independent test points throughout the usable volume, especially the near-screen area and expected ball trajectory corridor. Use bundle adjustment if initial estimates need refinement. A low calibration reprojection error alone does not establish accurate 3D measurements across a 13 m room.

For camera `i` with extrinsics defined as world-to-camera:

```text
X_camera = R_i * X_room + t_i
P_i = K_i [R_i | t_i]
```

Use undistorted normalized image points with extrinsic-only projection matrices, or undistorted pixel coordinates with `K[R|t]`; never mix those conventions. Perform triangulation using DLT/SVD or a well-tested OpenCV function, followed by optional nonlinear refinement to minimize reprojection errors. Reject points behind the cameras, outside plausible bounds, with excessive reprojection residuals or with poor ray-intersection geometry.

Use a robust confidence estimate influenced by camera count, ray angle, image localization error, reprojection residual and time skew. Report uncertainty alongside 3D coordinates.

### 9.3 Screen and projector registration

Measure the actual screen as a plane `n · X + d = 0`, with the unit normal facing the physical room. Survey its active projected corners, not just the room wall. If the flexible impact screen deforms, treat the nominal plane as an approximation and characterize the resulting error during impact tests.

A tennis ball is roughly 6.7 cm in diameter; the tracked center touches a rigid plane approximately one ball radius before the surface. For impact time, account for radius and direction of motion. For visual spawn, map the corresponding contact point onto the screen surface. For a deformable screen, validate empirically rather than assuming perfect rigidity.

Define normalized screen coordinates with origin top-left, `u` increasing right and `v` increasing down. Use an explicit projective/planar mapping from measured contact point to screen coordinates. For a planar rectangular screen, a basis mapping may be enough; use measured correspondences and homography to account for projector perspective if required. Verify display scaling, keystone, aspect ratio and Unity camera framing. Keep projector warp distinct from camera lens distortion.

Display a grid of calibration crosshairs in Unity and compare measured physical impacts with the projected locations. Save screen registration separately from camera calibration. Provide a technician mode for realignment after changing projector or screen geometry.

## 10. Real-time ball tracking pipeline

### 10.1 Acquisition contract

Each frame should carry at least:

```text
CameraFrame
  camera_id: string
  frame_id: integer
  trigger_id: integer | null
  device_timestamp_ns: integer | null
  host_monotonic_ns: integer
  width: integer
  height: integer
  pixel_format: string
  image: buffer
```

Acquire using bounded queues and preallocated buffers where the SDK allows. Respect SDK buffer ownership/lifetime. Copy only when necessary. Do not block acquisition threads on UI rendering, inference, network I/O or disk recording. Record dropped-frame metrics and recover from disconnection without corrupting synchronization.

### 10.2 Detection algorithm — MVP

Begin with controlled lighting and background rather than a complex neural network:

1. Use calibrated ROI or a predicted search window to narrow candidates.
2. Combine background subtraction, frame differencing and intensity thresholding for monochrome images. A monochrome camera cannot isolate yellow using HSV hue.
3. Use connected components, contour shape, apparent size and motion to reject noise, shadows, players and unrelated objects.
4. Estimate subpixel ball center where practical; include confidence, radius/diameter in pixels and an optional bounding box.
5. If the ball is missed, search a wider ROI using predicted trajectory and eventually return to full-frame search.
6. Evaluate on real frames with moving player, racket, machine feed, projected content and room lighting.

The ball may be only a few pixels wide at long distance; use calibrated focal length in pixels and `projected_diameter_px ≈ f_px * ball_diameter_m / distance_m` as an initial check. Do not assume that seeing the screen means a camera can accurately localize a fast-moving ball there. Camera placement, resolution and lens choice must address this directly.

If classical detection is insufficient, collect and label representative images for a small tennis-ball detector. Evaluate recall, false positives, localization and inference latency versus classical methods. Integrate neural detection as a pluggable alternative or reacquisition helper, not a dependency of the rest of the pipeline.

### 10.3 Stereo association and 3D measurement

- Group observations by a verified synchronization key or explicitly bounded time skew.
- Use epipolar geometry, candidate motion history, apparent size, confidence and expected 3D region to associate the same physical ball across views.
- Triangulate matched observations; enforce cheirality, reprojection error, ray angle and physical bounds.
- In a four-camera system, choose the best valid subset and robustly reject bad observations. Refine on all agreeing views rather than averaging unrelated pair solutions blindly.
- Keep detection, association and triangulation separately testable. A false cross-camera match can create an apparently plausible but wrong position.

### 10.4 State estimation and trajectory

Initial state vector: `[x, y, z, vx, vy, vz]` in `RoomXYZ` and SI units. Use timestamped 3D samples and fit short-window position/velocity, optionally using weighted least squares with robust loss. A constant-velocity Kalman filter with appropriate process noise is a reasonable starting point for association, but account for gravity and flight dynamics in prediction. An extended model can be added after baseline tests.

Start with approximately 5–12 valid synchronized samples for a robust velocity estimate, subject to measured frame rate, flight time and noise. Compute time from timestamps, not a nominal FPS. Do not over-smooth impacts or hit transitions. Track segment boundaries when acceleration becomes discontinuous due to racket strike, bounce or screen collision.

Core shot metrics:

- `speed_mps = norm(v)` and `speed_kph = 3.6 * speed_mps`.
- Horizontal angle, relative to forward direction toward the screen: `atan2(vx, -vy)`.
- Elevation angle: `atan2(vz, sqrt(vx² + vy²))`.
- Estimated 3D position, velocity and associated uncertainty.
- Screen impact position/time and quality flags.
- Predicted virtual landing location, separately identified from physically measured positions.

Do not label shot speed as racket-exit speed unless observed sufficiently near the strike. A near-screen speed is not identical to the initial speed because drag and trajectory evolution matter.

### 10.5 Physics model

Baseline trajectory model: gravity + optional calibrated quadratic drag.

```text
p_dot = v
v_dot = g - k_drag * |v_rel| * v_rel + a_magnus(optional)
```

`k_drag` is a configurable fitted coefficient in inverse meters, and `v_rel` is relative to air. For a first version, gravity-only is acceptable for a deterministic reference test; fit drag with recorded flight data before claiming realistic long-range tennis physics. Do not invent exact spin RPM. A monochrome camera observing an unmarked ball at distance will not necessarily resolve spin reliably. Later experiments may infer a curvature/rotation proxy or use marked balls and closer cameras, but spin should be explicitly `unknown` until measured reliably. Magnus effects, bounce restitution, friction and court surface parameters should be configurable and validated against physical reference shots.

Net height, virtual court dimensions and rules should be configurable or sourced from the appropriate tennis specification during implementation; do not confuse the physical 13 m room with a full regulation court.

### 10.6 Tracking quality and fallback behavior

- Short gaps: propagate state with uncertainty; distinguish predicted from measured samples.
- Long gaps: mark track lost and avoid fabricating a confirmed impact.
- Multiple balls: track IDs separately and select a valid outgoing shot based on direction, temporal context and confidence. Do not assume every moving ball is the one just hit.
- Incoming feed and screen rebound: classify by direction, location, timing and track history; both can be physically present simultaneously.
- If the impact region is not observed by the initial two-camera setup, provide a clearly marked predicted-impact mode. Record whether the impact was observed, interpolated from a validated near-plane segment or extrapolated. Never quietly report predicted impact as measured.

## 11. Physical ball to virtual ball handoff

### 11.1 Two modes recovered from previous discussions

| Mode | Behavior | Trade-off |
|---|---|---|
| A — Screen impact continuation (preferred latest direction) | Track actual outgoing ball, detect or estimate exact screen crossing/contact, then spawn the virtual ball at the matching projected point and continue flight | Strong real/virtual continuity; requires good near-screen tracking and screen registration |
| B — Early-flight simulation | Use the first reliable outgoing 3D samples to estimate initial trajectory, then simulate flight without requiring observed screen impact | Earlier prediction, supports rear cameras; vulnerable to prediction error and visual mismatch at the physical screen |

**Implementation direction:** Support both via configuration, but target Mode A for the primary player experience. Use early trajectory estimation to prepare the virtual shot and reduce apparent latency. Reconcile its final spawn position with the latest valid screen impact estimate. The user has not yet validated either mode on installed hardware.

### 11.2 Impact detection

For the room-facing screen plane with unit normal `n`, compute signed center distance `s = n · p + d`. Detect an approaching crossing of approximately `s = ball_radius` (adjust for measured screen characteristics). For two consecutive valid samples bracketing the contact threshold, estimate impact time by interpolation, or solve using the fitted flight model. Validate direction, screen boundaries and confidence.

The actual ball may stop or rebound before its center crosses the nominal zero plane. Use near-plane approach, trajectory discontinuity and timing together. Do not wait for an impossible center crossing. Project contact onto the screen plane and map to `(u, v)` for visual registration.

Prevent duplicate shot events from rebound, repeated near-plane detections, late packets and tracking ID resets. One accepted outgoing shot should produce exactly one unique handoff event. Enforce shot IDs and deduplication in both the vision service and Unity.

### 11.3 Unity virtual scene

The virtual scene represents the court continuation behind the screen. Use a calibrated virtual camera and projection framing so the displayed virtual spawn point appears at the actual physical impact point from the designated player viewpoint. The virtual net, opponent and far court sit beyond the screen plane in the virtual coordinate system. Exact virtual distance/scale and perspective are design decisions; first validate alignment and believable continuation.

On a handoff event:

1. Verify protocol version, event ID, shot ID, confidence, calibration ID and session state.
2. Map the room contact point and velocity to Unity world coordinates using the configured transform.
3. Spawn/activate a pooled ball at the matching virtual boundary point, with the converted velocity.
4. Optionally advance its state by measured event transport/render delay using the same flight model. Cap catch-up and log it; do not conceal excessive latency.
5. Simulate gravity/drag and collisions using consistent units. For deterministic custom physics, avoid applying Unity Rigidbody gravity a second time.
6. Record virtual net crossings, landing position, in/out result and scoring decisions.
7. Render the ball, trail if desired, court target and shot metrics.

Unity should be authoritative for virtual gameplay, while the vision service is authoritative for measured physical tracking. Do not let both systems score the same event independently. Use continuous collision detection or swept tests for high-speed virtual balls and thin net/court colliders. Match display refresh and physics timestep to measured performance; do not assume a 250 FPS camera requires 250 FPS projection.

### 11.4 Shot and session state machines

Proposed shot states:

```text
IDLE -> FEED_DETECTED -> READY_TO_HIT -> OUTGOING_TRACKING
     -> IMPACT_PENDING -> HANDED_OFF -> VIRTUAL_FLIGHT -> RESOLVED
```

Permit manually hit balls to enter outgoing tracking without a machine-feed event. Faults/loss can transition to `INVALID` or `LOST` with reason codes. A new physical shot must have a distinct ID. Screen rebounds and feeds are not valid outgoing shots unless a later strike produces a legitimate new outbound segment.

Proposed session states:

```text
BOOT -> SELF_CHECK -> READY -> ACTIVE -> PAUSED -> ENDED
                    \-> FAULT / SAFE_STOP
```

A fault should invalidate unsafe or untrustworthy shot processing and indicate that an operator is required; it must not silently continue showing fake tracking results.

## 12. Local data interface — proposed contract

Use a versioned schema and an explicit local IPC interface. Start with human-readable JSON for development, then profile before introducing Protobuf/binary transport. The following examples are illustrative synthetic data, not real measured shots.

### 12.1 Disposable track update

```json
{
  "schema_version": 1,
  "event": "track.update",
  "session_id": "demo-session-001",
  "track_id": "track-17",
  "sequence": 142,
  "capture_monotonic_ns": 1000000000,
  "coordinate_frame": "RoomXYZ_m",
  "calibration_id": "demo-cal-001",
  "position_m": [3.10, 1.42, 1.67],
  "velocity_mps": [1.1, -30.2, 2.4],
  "camera_ids": ["left", "right"],
  "confidence": 0.94,
  "reprojection_error_px": 0.7,
  "measurement_kind": "measured"
}
```

### 12.2 Reliable shot handoff

```json
{
  "schema_version": 1,
  "event": "shot.handoff",
  "event_id": "demo-event-008",
  "session_id": "demo-session-001",
  "shot_id": "demo-shot-008",
  "track_id": "track-17",
  "impact_monotonic_ns": 1046000000,
  "coordinate_frame": "RoomXYZ_m",
  "calibration_id": "demo-cal-001",
  "screen_contact_m": [3.15, 0.0, 1.78],
  "screen_uv": [0.485, 0.555],
  "velocity_mps": [1.1, -30.2, 1.9],
  "speed_kph": 109.0,
  "impact_kind": "interpolated_near_screen",
  "confidence": 0.91,
  "spin_rpm": null,
  "quality_flags": []
}
```

The example UV and speeds are illustrative. Actual UV comes from screen calibration; actual speed derives from the velocity vector. Use enums such as `measured_near_screen`, `interpolated_near_screen`, `predicted`, `invalid`. `monotonic_ns` values require a documented clock origin or synchronization offset between processes; do not subtract unrelated runtime clocks. On Windows, choose a common timebase or implement an offset handshake. Also store UTC ISO timestamps for session/reporting, separate from monotonic measurement timestamps.

### 12.3 Additional messages

- `system.health`: camera connection, FPS, sync skew, frame drops, calibration validity, service status and transport latency.
- `session.start`, `session.pause`, `session.end`: reliable and acknowledged.
- `game.shot_result`: virtual landing, score, net/out and mode-specific result from Unity.
- `machine.status`, `machine.command`: future integration only, disabled by default until supported.
- `shot.ack`: deduplication/acknowledgement if using a transport without delivery guarantees.

Use a localhost-only listener by default. Do not expose camera commands or machine control endpoints to the internet. Bound message size, validate input, handle disconnect/reconnect, and test the duplicate/out-of-order event behavior.

## 13. PUSUN Smart Pro ball machine integration

### 13.1 Existing machine context

Drop Shot uses a PUSUN Smart Pro automated tennis ball machine. Existing operations discussed in earlier chats include approximately 100 pressureless balls, operation over long business hours (up to approximately 18 hours/day), and a 3-second feed interval in one existing setup. These are facility context, not a fixed simulator firing rate. The actual machine settings for each simulator drill must be configurable and safe.

There is **no verified public or vendor-supported control API** in the recovered project context. Do not claim that the application can send commands, change spin/speed or synchronize firing over Bluetooth/Wi-Fi until documented and tested.

### 13.2 Integration levels

| Level | Behavior | Release gate |
|---|---|---|
| A — Standalone preset | Operator configures PUSUN directly. Simulator detects physical ball launch/feed and outgoing shots; no machine command path | MVP |
| B — Confirmed machine interface | Use documented, supplier-approved interface to read status or control permitted settings | Vendor documentation and bench validation |
| C — Adaptive game integration | Unity decides virtual opponent response; integration schedules an appropriate real feed subject to safety constraints and machine capability | Physical validation, reliable command feedback and safety interlocks |

A virtual opponent's rendered return and the physical PUSUN feed must eventually be coordinated. The screen cannot physically emit the virtual opponent's returned ball. If the machine cannot reproduce a requested trajectory/time, gameplay should use an achievable preset or show an explicit next-ball cue. Do not claim seamless rally simulation until this mapping is validated.

### 13.3 Safety and operational constraints

Provide an operator-controlled physical stop/interlock appropriate to the installed equipment, safe ball containment and protected projector/camera mounting. Software health/fault status is not a replacement for a hardware emergency stop. Machine commands must default disabled, fail safe on disconnect, require explicit operator enablement, and never initiate firing automatically during calibration, startup or fault recovery. Follow vendor guidance and site risk assessment. Protect people against unexpected feeds and keep cables/mounts out of the playable area.

## 14. Unity product screens and gameplay backlog

| Screen/mode | Core behavior | Priority |
|---|---|---|
| System setup / calibration | Camera status, sync, frame preview, screen alignment, test impact | MVP |
| Attract / home | Drop Shot branding, session start and mode selection | MVP basic |
| Free hit | Render court and ball continuation; shot count and speed | MVP |
| Target drill | Target areas, valid landing result and accuracy points | MVP or next increment |
| Session results | Shots, max/average speed, valid/invalid counts, landing map where available | MVP basic |
| Operator dashboard | Faults, calibration ID, capture FPS, latency, manual reset | MVP |
| Speed challenge | Compare measured shot speeds under consistent tracking conditions | Later |
| Virtual opponent | Configurable rally difficulty, virtual return path, eventually coordinated real feed | Later |
| Match play | Tennis rules, points/games/sets, clear rules for machine-fed rallies | Later |
| Ranking / history | Player records, monthly/all-time leaderboards, session filtering | Later |
| Coaching analytics | Shot consistency, placement and measured launch angles; optional pose integration | Later |

Brand context: Drop Shot has previously preferred a minimal luxury visual direction, including brown tones. For the simulator, this is a suggested UI styling reference, not a locked design. Prioritize readable high-contrast text on the projector, minimal on-court HUD and clear fault/status indicators on the operator display. Keep game rules, scoring and language in data/config rather than hardcoding each screen.

## 15. Local storage and analytics — proposed

SQLite tables (minimum suggested schema):

- `players`: optional local ID, display name, created_at. Permit anonymous sessions.
- `sessions`: session_id, player_id nullable, mode, start/end UTC, room/calibration/config versions, end_reason.
- `shots`: unique shot_id, session_id, event_id, capture/impact time, impact coordinate and kind, velocity/speed, direction angles, confidence, quality flags, tracking source, result status.
- `virtual_results`: shot_id, predicted/simulated landing, net/out/target result, score, physics configuration version.
- `system_incidents`: session_id, timestamp, component, severity, diagnostic reason and optional recording path.

Keep measured data, predicted values and game-generated data distinguishable in storage and reports. Count `ball_hits` from accepted outgoing shot events rather than camera detections. Define each ranking metric consistently across sessions and filter invalid/low-confidence shots as appropriate. If publishing rankings, obtain consent for names and avoid exposing raw camera imagery. Local session video/frames may capture identifiable people; default to limited retention and operator-controlled incident recording. No cloud account, payment or booking integration is required for MVP.

Suggested session metrics: accepted hits, invalid shots, maximum/mean/median measured speed, speed distribution, target hit rate, virtual landing heatmap, average confidence, tracking coverage and fault counts. Do not present movement distance, calories or physiological measurements without appropriate data and validation.

## 16. Configuration examples — proposed, not measured settings

```yaml
room:
  width_m: 6.5
  length_m: 13.0
  height_m: 4.0
  baseline_y_m: 10.0
  coordinate_frame: RoomXYZ_m
  screen:
    nominal_y_m: 0.0
    calibration_file: null
    active_width_m: null
    active_height_m: null
camera_system:
  source: synthetic  # synthetic | replay | hikrobot
  expected_camera_count: 2
  pixel_format: Mono8
  requested_fps: 200  # initial trial, not vendor guarantee
  exposure_us: 300   # initial trial; tune under real lighting
  trigger_mode: external  # software/free_run for bench tests
  cameras:
    - id: left
      serial: null
      calibration_file: null
    - id: right
      serial: null
      calibration_file: null
tracking:
  min_camera_views: 2
  min_velocity_samples: 5
  max_reprojection_error_px: 2.0  # preliminary rejection threshold
  max_sync_skew_us: 250           # preliminary engineering target
  ball_radius_m: 0.0335
  handoff_mode: screen_impact
  allow_predicted_impact: true
  spin_estimation_enabled: false
transport:
  host: 127.0.0.1
  tracking_udp_port: 51001
  reliable_event_port: 51002
machine:
  mode: preset_only
  direct_commands_enabled: false
storage:
  sqlite_path: data/simulator.sqlite3
  continuous_raw_recording: false
```

Validate configuration at startup. In live camera mode, missing serials, incompatible calibration, unknown screen registration or missing timing validation should produce a clear error rather than loading arbitrary defaults. Synthetic mode should work immediately without vendor SDK or real calibration files. The suggested ports and thresholds are initial design choices for Claude, not prior project commitments.

## 17. Latency and quality acceptance targets — proposed

Earlier discussions mentioned a real-time latency target below approximately 50 ms. Define and instrument the exact latency boundary rather than using one vague number. Measure camera capture to detection, synchronization, 3D update, handoff transport, Unity application and visible projector output. Software timestamps cannot alone establish projector photon latency; use a high-speed reference recording or equivalent physical measurement.

| Metric | Initial engineering target | Validation method |
|---|---|---|
| Synchronized capture | Start 100–200 FPS per camera; pursue ~249 FPS if reliable and useful | Actual frame timestamps, USB throughput and drop counters |
| Exposure skew | <0.25 ms proposed | Common pulsed target / verified trigger timing |
| Calibration reprojection | Aim ≤1 px average with no large outliers | Held-out calibration views |
| 3D position | Aim ≤5 cm error in defined usable volume | Surveyed static/dynamic target grid, independent reference |
| Speed | Aim ≤5% relative error within defined shot-speed range | Independent radar or high-speed reference |
| Screen contact | Aim ≤5 cm median and characterize tail errors | Calibrated screen impact grid, reference recording |
| Capture/impact to visible response | Target <50 ms where feasible; report p50/p95/p99 | High-speed physical timing test |
| Handoff deduplication | Zero duplicate accepted shot events in replay fixture | Automated event tests |
| Reliability | Stable full-session and multi-hour soak test | Camera drops, CPU/GPU load, memory, temps, HDMI/display status |

These are **proposed acceptance goals, not demonstrated results**. Tune based on real measurements and define the usable camera volume, ball-speed range, occlusions, lighting and test sample size when reporting accuracy. Never claim full-room or all-shot accuracy from a small static calibration test. Establish a baseline before changing hardware or algorithms.

## 18. Build order and implementation milestones

### Milestone 0 — Repository and hardware-independent scaffolding

- Inspect any existing files and preserve user code. Create a decision log for assumptions.
- Set up vision environment, synthetic acquisition, typed events and tests. Generate deterministic trajectories and projected synthetic 2D observations with known camera matrices.
- Create Unity project with a minimal court, projection boundary, test ball prefab and a debug launcher.
- Demonstrate one synthetic `shot.handoff` event spawning one virtual ball correctly.
- Document setup commands for Windows PowerShell and how to run with no connected cameras.

### Milestone 1 — Geometry, replay and simulation

- Implement calibrated camera projection/undistortion, stereo association and triangulation.
- Verify 3D reconstruction on synthetic known points and trajectories with realistic pixel noise and timestamp variation.
- Implement velocity estimation, screen contact solver, shot state machine, transport and event deduplication.
- Record synthetic/replay sessions to SQLite; build basic operator diagnostics.
- Validate orientation, physical units, handoff continuity and deterministic score results in Unity.

### Milestone 2 — One actual industrial camera

- Install actual vendor MVS viewer/SDK; identify camera and inspect capabilities.
- Implement Hikrobot adapter with mockable SDK wrapper and safe SDK shutdown.
- Capture Mono8 frames; log actual resolution, exposure, gain, FPS, frame IDs, device timestamps and drops.
- Test tennis ball visibility and classical detector at multiple distances with actual room lighting/projector.

### Milestone 3 — Synchronized stereo prototype

- Install temporary mounts and confirm field overlap; validate trigger wiring with supplier.
- Test common hardware trigger and quantify skew; do not trust software start calls to produce simultaneous exposure.
- Calibrate both cameras in the measured room coordinate frame.
- Test held-out known 3D targets, tossed balls, controlled shots and independent speed/impact reference.
- Compare rear-camera and nearer-screen configurations. Choose based on detection and impact error, not assumption.

### Milestone 4 — Projected playable MVP

- Register projector and physical impact screen, validate screen UV and Unity spawn point.
- Enable free hit, target practice and basic session results with manual/preset ball feed.
- Test actual screen deformation/rebounds, direction classification, duplicate prevention, low-confidence fallback and safe shutdown.
- Measure end-to-end latency, player experience, CPU/GPU load, display stability and sustained FPS.

### Milestone 5 — Decide whether to expand to four cameras

Add cameras only after the two-camera results reveal an important coverage, occlusion or accuracy gap that cannot be solved with placement/lighting/algorithm improvements. Verify that USB controllers, cables, triggers and CPU/GPU can sustain four synchronized feeds. Add N-camera support without rewriting gameplay or event schemas.

### Milestone 6 — Advanced gameplay and integration

Add virtual opponent, adaptive drills, tennis scoring, player profiles, rankings, optional bilingual interface and validated PUSUN control. Add spin/pose only with a clearly defined measurement and independent test plan. Do not allow these features to block the core simulator MVP.

## 19. Required tests and diagnostic tools

Minimum automated tests:

- Known 3D point projects into two cameras and reconstructs within tolerance; test camera pose direction and axis conversion.
- Distortion and ROI handling: normalized/pixel projection conventions do not mix.
- Reject near-parallel rays, behind-camera points, outliers and mismatched triggers.
- Simulated missing frames, out-of-order timestamps, duplicate frame IDs and camera reconnect.
- Fit velocity to timestamped synthetic measurements with noise; verify m/s to km/h conversion and angle signs.
- Screen intersection with ball radius, oblique trajectories, no intersection, outside-screen hit and flexible-screen approximation.
- Incoming feed, outgoing shot, rebound, no hit, occlusion and multi-ball cases.
- A repeated/late handoff produces only one Unity ball and one shot database record.
- Unity room-to-world transformation, gravity, deterministic trajectory, continuous collision and projected alignment.
- Replay is reproducible without industrial camera SDK installed.
- Calibration version mismatch, transport loss, operator pause and fault disable live processing as intended.

Hardware diagnostics should provide per-camera FPS, exposure, gain, frame count, dropped frames, queue depth, time skew, detection confidence, 2D overlay, 3D plot, reprojection error, trajectory, predicted/observed impact, handoff latency, CPU/GPU/memory and projector display status. Record short annotated replay clips around faults when enabled. Avoid heavy debug rendering in the acquisition hot path.

## 20. Unresolved decisions and constraints

| Open item | Required next action |
|---|---|
| Latest camera quote versus actual order/delivery | Confirm purchase status and check exact labels, lens variant and cable type against supplier paperwork |
| Camera hardware trigger and pinout | Obtain exact model manual, voltage/current/pulse specifications and approved wiring; validate timing |
| Lens coverage / two-camera placement | Measure actual FOV, ball size in pixels and stereo overlap at working distances; choose layout by trial |
| Room dimensions / baseline inconsistency | Survey physical screen, usable space, baseline and wall clearance |
| Projector model, lens, throw and screen size | Confirm actual projector model, resolution, refresh, throw ratio, active screen size, mounting, input lag and screen registration |
| Capture throughput | Measure USB controller topology, cable stability, real FPS and concurrent traffic |
| Impact vs early-flight mode | Validate actual screen handoff; keep explicit early prediction option |
| Spin | No validated direct measurement method; omit from required MVP metrics |
| PUSUN API | Vendor-supported interface not confirmed; use preset-only mode |
| Game rules | Exact opponent behavior, scoring and ranking criteria not finalized |
| User identity / facility integration | Booking, payments, mobile app and data sync not committed to MVP |
| Existing code | No verified repository or code was available in recovered context; inspect user workspace |
| GPU HDMI instability | Investigate separately and demonstrate sustained Unity/vision operation |
| Performance | No measured accuracy, latency or camera frame-rate results yet |

## 21. Claude Code — instructions to begin implementation

You are the software engineering agent building Drop Shot Tennis Simulator. Use this document as the project context and initial specification, but treat **PROPOSED** and **TBD** items as engineering hypotheses rather than factual commitments. Do not assume cameras or SDK are installed. Do not invent vendor APIs or pretend hardware has been tested.

1. Inspect the current repository and environment before changing files. Report existing modules, dependency constraints and any contradictions with this specification.
2. Create or update an architecture document, decision log and phased task list. Preserve user decisions: Windows RTX workstation, two synchronized cameras first, Unity, real-ball screen continuation, PUSUN preset first, four-camera expandability.
3. Implement the smallest end-to-end working synthetic prototype first: synthetic camera/trajectory source → stereo geometry → shot event → Unity ball continuation → basic session metrics.
4. Make camera acquisition, calibration, detection, triangulation, tracking, handoff, transport and game logic separate modules. Do not couple Unity to a specific camera model.
5. Write deterministic tests and reproducible commands. Include test outputs and clearly identify mocked vs measured behavior. Keep code ready for replay and actual industrial camera input.
6. Add real Hikrobot SDK support after validating available SDK documentation and device access. Keep hardware trigger configuration safe and vendor-verified. Do not guess register names or pinouts.
7. Use configuration files for geometry, calibration, ports, FPS, exposure, machine mode and physics. Never hardcode unverified camera placement or screen dimensions.
8. Prioritize correct measurement and reliable handoff over fancy graphics, cloud backend, neural model training or advanced game modes. Profile before optimizing. Add advanced features only after the core works.
9. At every milestone provide a short progress summary, changed files, exact commands to run/tests to reproduce, known limitations and next steps. Do not report production readiness until physical acceptance tests pass.

Suggested first prompt to Claude Code:

> Read this entire `DROP_SHOT_TENNIS_SIMULATOR_MASTER_CONTEXT.md`. Inspect the workspace before modifying it. Implement Milestone 0 and start Milestone 1 with a hardware-independent Python vision service, deterministic synthetic stereo data, calibrated triangulation, shot handoff event, automated tests and a minimal Unity C# receiver/ball continuation. Keep the design compatible with Hikrobot MVS, two to four hardware-synchronized cameras, and the specified Windows PC. Do not assume a PUSUN API or real cameras are available. Document exactly how to run and test the prototype, and list decisions or measurements still required. If the Unity editor is not installed or available, create the C# implementation and tests/project setup instructions without claiming they were executed.

## 22. Provenance and scope

This is a consolidated engineering handoff, not a verbatim chat transcript. Recovered sources include the original Build Tennis Simulator discussions beginning 16 November 2026, the late-November camera and PC comparisons, the 1 December recovery conversation, camera quote `imRN2612-Q003A.pdf`, cable datasheet `MV-ACU3-MBMs-AM-SF_datasheet_20261013.pdf` (also referenced with `(1)` filename suffix in the previous chat), Windows/remote access and GPU/HDMI discussion on 2 December, and related Drop Shot mobile/statistics concepts. The historical source retrieval yielded excerpts rather than every full conversation. Exact missing details have been marked TBD; engineering implementation guidance is newly proposed and should be validated. Do not interpret the file as a supplier-verified final BOM or a completed software build.
