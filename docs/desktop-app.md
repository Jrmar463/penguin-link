# Desktop app

The app is a Svelte 5 UI (`app/src`) inside a Tauri 2 shell (`app/src-tauri`). It never talks to a
flight controller itself: everything goes through Penguin Core over `penguin-link/1`.

| Drone in the profile | Where Core runs |
|---|---|
| Practice drone | On the laptop. The app starts the bundled Core with `--connect none` and switches it to the practice drone. |
| Flight controller on USB | On the laptop. Core finds it by itself when it's plugged in (auto-connect), or the profile names the port. |
| Penguin on Wi-Fi | On the Penguin's Pi. The app connects to `ws://<address>:8765/ws`. |

## Get the Windows installer

Every push builds one on GitHub Actions (workflow **Desktop app**). Open the run, download
**PenguinLink-Windows-installer**, unzip it and run the `.exe`. It installs for the current user, so
no admin rights are needed. It isn't code-signed yet, so Windows SmartScreen asks first: choose
**More info › Run anyway**.

## Work on the UI

```bash
cd core && pip install -e .[dev] && python -m penguin_core --connect practice   # terminal 1
cd app && npm install && npm run dev                                           # terminal 2, open http://localhost:5173
```

`npm run check` (types), `npm test` (unit tests), `npx tauri dev` (the real window; needs a Core
program in `src-tauri/binaries`, see the README there).

## What's in this build

- **Connect (top bar chip, any screen):** auto-connect when a flight controller is plugged in, switch
  drones, practice drone, Penguins found on Wi-Fi or over USB, and a teacher-only manual link
  (port and baud, UDP, TCP). Every problem (port busy, no permission, silent board, unplugged,
  missing driver, flashing mode) has a help card.
- **Devices:** the connection, the board card (board name from ArduPilot's board ID, every serial
  port with its chip UART, label, pins and live traffic), plus only the extras in use: the drone's
  Wi-Fi (join and switch back), the drone computer over USB (Pi USB gadget setup) and a watch-only
  backup ground station. More come from "Add a device".

- **Home:** "I'm back to fly" (saved profiles) or "Set up a new drone"; profiles export and import as
  `.penguin.json` files. Importing never changes the drone; a teacher applies a class area.
- **Fly:** live field map (take-off spot, drone with heading, trail, target and distance to it);
  flight area with sliders, number boxes and drag handles that snap to 1 ft; markers (AprilTag,
  trained image, colour) with names, logging and LED colour; arm checklist, take off, exact moves
  ("forward 5 ft", "turn 90°"), fly to a spot, return to start; tape-measure check.
- **HUD:** full screen with heading and height tapes, the live map (small or big), a Controller /
  Laptop / Autonomous panel, keyboard flying, and STOP, Land and Return to start always pinned.
- **Setup:** the workspace shell. A page list on the left (Ports, Controller, Sensors, Safety,
  Motors, Summary) with Next and Back buttons; it reopens the last page. Each page is still empty and
  says what it will do. Pages live in `app/src/screens/setup/<page>/`.
- **Safety:** STOP once hovers, twice lands; student areas can only shrink the teacher's; nothing goes
  past 40 × 40 × 40 ft; only the app (not other web pages) can command Core.

Not yet: the camera stream, the Setup pages' contents, Plan, Code, Devices, Analyze and Teach workspaces.
