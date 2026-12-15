# Penguin Link: guide for segment threads

Penguin Link is built in small segments, one thread, one branch and one pull request each.
The list is the "Penguin Link build segments" plan (https://claude.ai/artifact/LeeRN6d9kVxXa1WxAfNNuy).
Segments run **one at a time**, and each is polished before the next starts.

## The five rules

1. **Start from the sources.** Read the feature-inventory rows your segment owns, then the source
   tools' code for those rows: Betaflight Configurator, QGroundControl, Mission Planner,
   ESC Configurator and ArduPilot itself. Match at least their full functionality, then make it
   friendlier. Design from their code, not from memory.
2. **Build firmware-neutral, prove on ArduPilot.** Pages talk to Core's settings and command API,
   never to MAVLink or MSP directly. ArduPilot is wired up first because it is the Penguin. PX4 and
   Betaflight plug into the same pages in their adapter segments.
3. **Every check has help.** Each warning says what happened, why it matters, how to fix it (a Fix
   button when possible) and a Learn more line, using the shared help card from segment F3.
4. **Stay in your lane.** Edit your own folder (for example `app/src/screens/setup/ports/`) plus
   small, named additions to shared files. Shared pieces (`app/src/lib/`, `app/src/components/`,
   `app.css`, Core's gate and adapters) change only in a Foundation segment (F0 to F3).
5. **Finish the loop.** Unit tests, a SITL or practice-drone test for anything that writes to the
   drone, the preview app republished, and a short "try it" note for Marcus.

## Where things are

| Path | What |
|---|---|
| `core/` | Penguin Core (Python): the only link to the flight controller, behind the safety gate. See `docs/core-protocol.md`, `docs/safety.md`. |
| `app/src/screens/` | One file or folder per workspace (Home, Fly, HUD, Setup). |
| `app/src/screens/setup/` | Setup workspace. `pages.ts` lists the pages; each page has its own folder (`ports/`, `controller/`, `sensors/`, `safety/`, `motors/`, `summary/`). A page segment replaces its folder's `EmptyPage` with the real page. |
| `app/src/lib/` | Shared app state, the Core client, and `browserCore.ts` (the in-page practice drone for the preview). |
| `app/src/components/help/` | Help card, Learn more, "Teach this", Ctrl K search and app Settings. How a page uses them: `docs/help-and-search.md`. |
| `docs/desktop-app.md` | How to run, test and package the app. |

## Checks before a PR

```bash
cd app && npm ci && npm test && npm run check && npm run build:preview
cd core && pip install -e .[dev] && pytest          # when Core changed
```

SITL: ArduPilot `Copter-4.6.3`; set `PENGUIN_SITL_BIN=<ardupilot>/build/sitl/bin/arducopter`.

## Preview app

Marcus tries changes in the preview artifact (https://claude.ai/artifact/4bsvjeRvsqL4hSP5Tw1nJV)
instead of reinstalling. After every UI change, run `npm run build:preview` and republish every file
in `app/dist-preview/` to it (replace mode).

## Writing style

The app is for a smart 10-year-old: short sentences, plain words, no jargon without a Learn more.
