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
| `arm`     | none | Switches to GUIDED, arms, and records the take-off point as the centre of the flight box. |
| `takeoff` | `altitude` | The gate clamps the height to the flight box. |
| `goto`    | `north`, `east`, `altitude` | In metres from the take-off point. Anything outside the box is refused. |
| `hold`    | none | Hovers in place. It's never blocked. |
| `land`    | none | It's never blocked. |
| `disarm`  | none | Only allowed on the ground. The apps never disarm in the air; only the radio kill switch does that. |

## HTTP

`GET /api/hello`, `GET /api/state`, `POST /api/command {name, args}`,
`GET /api/params`, `POST /api/params/fetch`, `PUT /api/params/{NAME} {value}`.

## Known items for step 2

- **Heartbeat sharing.** Core identifies as ground station system ID 255 so that ArduPilot's lost-GCS failsafe
  watches it. If QGroundControl or Mission Planner also connects as ID 255, its heartbeats can hide a dead Core.
  Step 2 gives backup ground stations a different system ID and tests that failsafe in SITL.
- **Parameter writes are not gated yet.** The teacher PIN for parameter writes comes in step 3.
