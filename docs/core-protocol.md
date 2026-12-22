# Penguin Core protocol, `penguin-link/1`

Core listens on `127.0.0.1:8765` by default (`--host 0.0.0.0` on the Pi).

## WebSocket `/ws`

On connect, Core sends a `hello` message:

```json
{"type": "hello", "protocol": "penguin-link/1", "firmware": "ardupilot",
 "capabilities": {"autonomous_flight": true, "position_hold": true, ...},
 "flight_box": {"half_width_north": 1.5, "half_width_east": 1.5, "max_altitude": 1.5, "min_altitude": 0.3}}
```

Then it sends `state` 5 times a second. The main fields are `link_ok`, `armed`, `flying`, `mode`, `altitude`
(metres above take-off), `x_north`/`x_east` (metres from the take-off point), `roll`/`pitch`/`yaw`
(degrees), `battery_voltage`, `battery_percent`, `rc_present`, `prearm_ok`, `prearm_messages` and `heartbeat_age`.

Step 2 adds these `state` fields: `no_controller`, `flight_box` (the box in force right now), `unlocked`, `teacher_stop_present`
and `events` (recent safety events, such as "Lost the app. Holding position.").

`hello` also carries `client` (this connection's ID) and `pin_required`.

The desktop app adds these `state` fields: `class_box` (the teacher's box), `student_box` (the student's own smaller box, or
`null`) and `practice` (true for the built-in practice drone). `hello` adds `practice` and `hard_max_box` (40 x 40 x 40 ft).

The app must send `{"type": "ping"}` every second. If the app that armed stops pinging while the drone is flying, Core holds
and then lands. To change role, an app sends `{"type": "join", "role": "teacher" | "teacher_stop", "pin": "..."}`. Core answers
with `{"type": "joined", "ok": true}`.

The app sends commands like this:

```json
{"type": "command", "id": 7, "name": "goto", "args": {"north": 1.0, "east": 0.5, "altitude": 1.2}}
```

and Core replies:

```json
{"type": "result", "id": 7, "ok": false, "error": "That point is outside the flight box"}
```

## Commands

| name      | args | Notes |
|-----------|------|-------|
| `arm`     | `checklist_done: true` | Switches to GUIDED, arms, and records the take-off point as the centre of the flight box. Only accepted over the WebSocket from a pinging app, after the PIN if one is set, and with the Stop page open in no-controller mode. |
| `stop`    | none | Hover. A second `stop` within 3 s lands. It's never blocked. |
| `unlock` / `lock` | `pin` | Teacher PIN for arming and settings. |
| `set_pin` | `pin` (4 to 8 digits, or `null` to remove it) | Sets the teacher PIN from the app, on the ground, from a pinging app. With no PIN yet anyone may set one; changing or removing it needs the unlock. The one who sets it stays unlocked. Kept in `teacher_pin.json` in Core's `--data` folder; a PIN given with `--pin` wins and can't be changed from the app. `state.pin_required` follows it. |
| `takeoff` | `altitude` | The gate clamps the height to the flight box. |
| `goto`    | `north`, `east`, `altitude` | In metres from the take-off point. Anything outside the box is refused, and speed is capped. |
| `hold`    | none | Hovers in place. It's never blocked. |
| `land`    | none | It's never blocked. |
| `turn`    | `degrees`, `relative` (default true) | Turns on the spot while flying. Relative: + is clockwise, -360 to 360. Absolute: 0 is north. |
| `set_box` | `scope` (`class` or `student`), `box` | Changes the flight area, on the ground only. `box` has `half_width_north`, `half_width_east`, `max_altitude`, `min_altitude`, `max_speed` in metres and m/s. `class` needs the teacher unlock when a PIN is set. `student` can only shrink the class box; `box: null` clears it. Nothing can go past 40 x 40 x 40 ft or 2 m/s. |
| `disarm`  | none | Only allowed on the ground. The apps never disarm in the air; only the radio kill switch does that. |

## Settings

Every change to the drone's settings goes through Core's settings engine (`settings.py`). The app sends

```json
{"type": "settings", "id": 9, "op": "write", "args": {"changes": {"FENCE_ALT_MAX": 42}, "label": "Safety: height limit"}}
```

and Core replies `{"type": "settings", "id": 9, "ok": true, ...}`, or `ok: false` with `error`, `problems`
(`[{name, kind, text}]`, one per setting) and `can_override` (every problem is only a warning, such as a value outside
ArduPilot's usual range; send again with `allow_out_of_range: true` once the teacher says yes).

| op | args | Notes |
|----|------|-------|
| `list` | `info` (default true) | Every setting, plus what each means (`info`: ArduPilot's display name, description, units, range, choices, bits, reboot/read-only/calibration flags). |
| `refresh` | none | Read every setting from the FC again. Settings changed by another app since are recorded as an `outside` history entry. |
| `write` | `changes`, `label`, `allow_out_of_range` | All or nothing: if one setting fails, the others are put back. `*_ENABLE` settings are written last. Returns the history `entry`, or `null` if nothing changed. |
| `undo` | `entry`, `force` | Writes the old values back as a new entry (undoing an Undo is Redo). Refuses, with `can_override`, if a setting changed again since. |
| `history` | none | Newest first. Each entry: `id`, `t`, `kind` (`change`, `undo`, `restore`, `baseline`, `outside`), `label`, `who`, `changes` (`[{name, old, new}]`), `reboot`, `undo_of`, `undone_by`. |
| `backup` / `backups` / `get_backup` / `rename_backup` / `delete_backup` | `name`, `id` | One file per backup, per drone. |
| `compare` | `against`: `baseline` (`mode`), `backup` (`id`) or `file` (`text`: Penguin Link JSON, QGC `.params` or Mission Planner `.param`) | Rows `{name, now, want, pick, status, why}`. Counters, read-only settings and (from another drone) calibration start unticked. |
| `apply` | `changes`, `label`, `kind` (`restore` or `baseline`) | Makes a backup first, then one undoable entry. |
| `reboot` | none | Restarts the FC (motors off only). `state.settings.reboot_needed` lists settings waiting for a restart. |

`write`, `undo`, `apply` and `reboot` pass the safety gate (`SafetyGate.check_settings`): teacher unlock when a PIN is set,
drone connected, motors off. Renaming or deleting a backup needs the teacher unlock. Reading is always allowed.

`state` carries `settings`: `{loaded, count, total, rev, reboot_needed, drone}`. `rev` goes up whenever the history or the
backups change. History and backups live in `~/.penguin-link/drones/<drone>/` (`--data` changes it); the practice drone
keeps them in memory.

## Connect (segment F2)

Core can start with no drone (`--connect none`) or looking for one (`--connect auto`, the default), and the app changes the
link at runtime. `hello` adds `connected` (false while no drone is linked) and `link_rev`; Core sends `hello` again whenever
the link changes, because the firmware and capabilities may have changed with it. `state.link` is
`{status, auto, spec, label, board, problem, hints, forward, forward_to, rev}`, where `status` is `off`, `searching`,
`opening`, `on` or `identified` (a board Core can name but not drive yet, such as Betaflight or PX4; Core lets go of its port).

The app sends `{"type": "link", "id": 3, "op": "...", "args": {...}}` and gets `{"type": "link", "id": 3, "ok": ...}` back.
The ops are:

| op | args | does |
|---|---|---|
| `ports` | | USB devices: flight controllers, bootloaders, DFU, radios, Pis, with `kind`, `board`, `driver_problem` |
| `connect` | `{kind: practice}`, `{kind: serial, device, baud}`, `{kind: udp, port}`, `{kind: tcp, host, port}` | switch to that drone (turns auto-connect off) |
| `disconnect` | | no drone |
| `auto` | `{on}` | QGC-style auto-connect: a flight controller that has been plugged in for 1 s is opened and probed |
| `board` | | the board card: name, MCU, every serial port with chip UART, label, pins and default use; `live` adds bytes per second from `@SYS/uarts.txt` |
| `can` | `{bus}` (1 or 2) | listens to a CAN port for 3 s and lists its DroneCAN devices: `{id, name, health, mode, uptime, software, hardware, uid}`. Only looks, and only with the motors off (`core/penguin_core/dronecan.py`) |
| `forward` | `{host, port}` or `{}` | send a watch-only copy of the drone's MAVLink to a backup ground station (teacher, when a PIN is set) |

`connect`, `disconnect` and `auto` are refused while the motors are on. Also over HTTP as `POST /api/link/{op}`.
Board names come from ArduPilot's own lists (`core/tools/make_board_meta.py` makes `data/ardupilot_boards.json` from
`board_types.txt`, every `hwdef.dat` and board README). A Betaflight board is named over MSP, with the ArduPilot target for it.

## HTTP

`GET /api/hello`, `GET /api/state`, `POST /api/command {name, args}`,
`GET /api/params`, `POST /api/params/fetch`, `PUT /api/params/{NAME} {value, allow_out_of_range}` (through the settings
engine, so it shows in the history; 403 with the reason when refused), `GET /api/settings/history`,
`POST /api/settings/{op}` (the same requests as the `settings` message),
`GET /stop` (the teacher Stop page).

Only the app may drive the drone. Core refuses WebSocket connections and HTTP writes whose `Origin` is a web page other
than the app itself (`tauri://localhost`, `http://tauri.localhost`, the dev server, or Core's own address in web mode).
Clients with no `Origin`, such as student Python, are allowed.

## Practice drone

`python -m penguin_core --connect practice` starts Core with a built-in practice drone, so the app works with no drone and
no simulator. It arms, climbs, flies, turns, holds, lands and disarms, and its battery runs down. `--practice-radio no`
makes it act like a drone with no radio controller set up, so the stricter no-controller rules apply. `--ui <folder>`
serves a built copy of the app (web mode).

See `safety.md` for the safety design and the open items.
