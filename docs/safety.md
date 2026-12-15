# Safety design (Phase 1, step 2)

Safety comes in layers, and each layer still works when the one above it fails.

| Layer | Lives in | Still works if |
|---|---|---|
| 1. Teacher's radio (when used) | Radio + FC | The Pi, Wi-Fi and laptop are all dead |
| 2. FC failsafes and fence | ArduPilot (`baseline.py`) | Core or the Pi has crashed |
| 3. Safety gate | Penguin Core (`gate.py`, `core.py`) | A student program is wrong or malicious |
| 4. Class rules | Gate + apps | Students click things they shouldn't |

Connection changes (switch drones, disconnect, auto-connect) are refused while the motors are on, and an unplugged cable
never drops the link while armed. MAVLink forwarding to a backup ground station is watch-only: Core sends a copy and passes
nothing back, so a second station can't skip the gate.

## Radio mode vs no-controller mode

Core reads the mode from the flight controller's own setup instead of guessing from radio signals.
Some receivers keep looking "alive" for a while after the radio stops.

- **Radio mode** (`FS_THR_ENABLE` ≠ 0): the FC refuses to arm without the radio and lands if the radio is lost.
- **No-controller mode** (`FS_THR_ENABLE` = 0, or not read yet): every stop travels over Wi-Fi, so:
  - the flight box shrinks to 2/3 of its size (3 × 3 × 1.5 m becomes 2 × 2 × 1 m) and speed is capped at 0.5 m/s
  - arming needs the **teacher Stop page** (`/stop`, on a phone) to be open and connected
  - the FC's lost-Core failsafe fires after 2 s instead of 3 s
  - a teacher can forbid this mode completely (`--no-controller forbid`)

## What lands the drone, and when

| What fails | Who notices | What happens | Tested in SITL |
|---|---|---|---|
| The app that armed disappears (laptop Wi-Fi drop, closed lid) | Core (no app heartbeat) | Hover after 2 s; land after 10 s. If the app comes back, the drone stays put. | `test_app_lost_holds_then_lands` |
| Core freezes or the Pi crashes | FC (no Core heartbeat) | FC switches to LAND by itself | `test_core_frozen_fc_lands_by_itself`, `test_no_controller_mode` |
| Student presses Stop | Core | Hover. A second Stop within 3 s lands. | `test_arm_takeoff_move_hold_land` |
| Teacher presses Land on the Stop page | Core | Land. This is never blocked, not even by the rate limit. | `test_server.py` |
| Command outside the box, too high, or too fast | Gate | Refused with a plain-English reason. Heights are clamped. | `test_gate.py` |
| Disarm requested in the air | Gate | Refused. Only the radio kill switch can do that. | `test_gate.py`, SITL |
| Drone flips or crashes | FC (`FS_CRASH_CHECK`) | Disarm | (FC built-in) |
| Too high | FC fence (`FENCE_ALT_MAX`) | Brake, or land | (FC built-in) |

## Class rules

- Arming needs the pre-flight checklist ticked (`checklist_done`) and must come from an app that sends heartbeats.
  A plain HTTP request can't arm.
- Optional teacher PIN (`--pin`) locks arming and every parameter change until it's entered.
- Settings change only with the motors off, and every change is recorded with Undo (`settings.py`). A change set is all
  or nothing, so a half-written setup can't happen.
- Commands are limited to 5 per second per app. Stop, Hold and Land are never limited.

## Open items

- **Polygon fence.** It comes with the room map in Phase 3. For now the FC fence covers altitude only, and Core's box covers the sides.
- **Low-battery landing.** It needs the Penguin's real cell count and voltages, so it's set with the board-specific baseline in step 4.
- **Backup ground stations.** QGroundControl or Mission Planner must connect with a system ID other than 255,
  or their heartbeats would hide a frozen Core from the FC.
- **ArduPilot 4.7 changes.** 4.7 renames some arming parameters. `baseline.py` is tested against 4.6.3, so re-check it before moving to 4.7.
- **Student-coded safeguards (Phase 2).** These can only tighten the limits above, never loosen them.
