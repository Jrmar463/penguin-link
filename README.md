# Penguin Link

A friendly ground station and coding tool for teaching with drones. It works with
ArduPilot (the Penguin), PX4 (DEXI 5) and Betaflight (FPV quads), and it's built so
a smart 10-year-old can set up, fly and start coding.

**Status:** the first desktop app build: Home (drone profiles, import/export), Fly (flight area,
markers, live tracking, exact moves), the HUD and the Setup workspace shell, flying a built-in practice drone or a real
Penguin through Penguin Core's safety gate. See [docs/safety.md](docs/safety.md) and
[docs/desktop-app.md](docs/desktop-app.md).

## Layout

| Folder  | What it is |
|---------|------------|
| `core/` | **Penguin Core** (Python). This is the only program that talks to the flight controller. It owns the live drone state, the parameter cache and the safety gate. |
| `app/`  | **The desktop app**: Svelte UI in `app/src`, Tauri shell in `app/src-tauri`. The Windows installer bundles Core. |
| `docs/` | Design notes and the Core protocol. |

The Pi setup and the student library come in later steps.

## How it fits together

```
Desktop app / Pi web mode / student programs
            │  WebSocket + HTTP  (penguin-link/1)
            ▼
      Penguin Core ── Safety gate ── Firmware adapter ── flight controller
                                     (ArduPilot now; PX4, Betaflight later)
```

Every command goes through the safety gate, whether it comes from a button, Blockly
or student Python. Land and Hold are never blocked.

## Run Core

```bash
cd core
pip install -e .[dev]
python -m penguin_core --connect tcp:127.0.0.1:5760                 # ArduPilot SITL
python -m penguin_core --connect udpin:0.0.0.0:14551 --origin LAT,LON,ALT  # on the Penguin's Pi (no GPS)
python -m penguin_core --connect practice                            # built-in practice drone
```

Then open http://127.0.0.1:8765/docs to see the API.

## Tests

```bash
cd core
pytest                                                   # unit tests
PENGUIN_SITL_BIN=/path/to/ardupilot/build/sitl/bin/arducopter pytest   # plus real flights in SITL
```

To build the simulator (Linux or WSL2 on Windows), use ArduPilot tag `Copter-4.6.3`:
`./waf configure --board sitl && ./waf copter`.

## License

GPL-3.0. See `LICENSE`.
