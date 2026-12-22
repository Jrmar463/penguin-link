// The Setup workspace's pages, in the order a new drone is set up.
// Each page lives in its own folder (setup/ports/, setup/controller/, ...) and is
// built by one segment of the build plan. Adding a page = one entry here plus its folder.
import type { Teach } from '../../lib/teach';

/**
 * Something on a page that Ctrl K search should find. Put
 * data-search-id={id} on its row in the page, and search scrolls to it and
 * makes it glow. Use plain words for the label ("Height limit"), and the
 * firmware's names in words ("FENCE_ALT_MAX").
 */
export interface PageSearchEntry {
  id: string;
  label: string;
  words?: string;
  /** Only a teacher can change it. */
  teacherOnly?: boolean;
}

export type SetupPageId = 'ports' | 'controller' | 'sensors' | 'safety' | 'motors' | 'summary';

export interface SetupPage {
  id: SetupPageId;
  label: string;
  /** One line under the label in the page list. */
  short: string;
  /** What the page is for, in a sentence a student can read. */
  about: string;
  /** What the page will let you do, shown while the page is still empty. */
  coming: string[];
  /** Build-plan segment that fills this page. */
  segment: string;
  icon: string;
  /** "Teach this" notes for the page (lib/teach.ts), added by its segment. */
  teach?: Teach;
  /** What Ctrl K finds on this page, added by its segment. */
  search?: PageSearchEntry[];
}

export const SETUP_PAGES: SetupPage[] = [
  {
    id: 'ports',
    label: 'Ports',
    short: 'What is plugged in where',
    about: 'Tell the flight controller what is wired to each of its ports, so it can talk to the receiver, sensors and the Pi.',
    coming: [
      'A list of your ports and the part on each one',
      'Pick what is on each port and its speed (baud rate)',
      'A wiring check that spots two things on one port',
      'A wiring diagram you can print',
    ],
    segment: 'S1',
    teach: {
      what: 'Lists every port on the flight controller and the part wired to each one. Open a port to see its wires. You choose each part, and the page fills in the job and the speed. It also checks for common wiring mistakes.',
      say: [
        'Each part plugs into one port. Find the receiver, the flow sensor and the Pi in the list, and open each one.',
        'Follow a wire with your finger: TX always goes to RX. One talks, the other listens.',
        'A green dot means the drone hears that part right now.',
        'On the practice drone, change the Pi\'s speed and watch what the page says. Then press Fix.',
      ],
      mistakes: [
        'Wiring TX to TX. The port stays quiet. Swap the two wires.',
        'Changing a port and not restarting. The drone reads its port settings only when it starts.',
        'Touching wires with the battery in. Unplug the battery and USB first, every time.',
      ],
      time: '15 minutes',
      words: ['port', 'tx-rx', 'baud-rate'],
    },
    search: [
      { id: 'ports:receiver', label: 'Receiver port', words: 'serial rx elrs crsf sbus radio uart rcin', teacherOnly: true },
      { id: 'ports:pi', label: 'Raspberry Pi port', words: 'serial drone computer companion 921600 mavlink telem uart', teacherOnly: true },
      { id: 'ports:flow', label: 'Flow sensor port', words: 'serial optical mtf micoair uart', teacherOnly: true },
      { id: 'ports:gps', label: 'GPS port', words: 'serial uart', teacherOnly: true },
      { id: 'ports:penguin', label: 'Set up the Penguin\'s ports', words: 'serial wizard quick', teacherOnly: true },
      { id: 'ports:print', label: 'Print the wiring page', words: 'wires pads solder drawing sheet paper' },
      { id: 'ports:can', label: 'CAN devices', words: 'dronecan uavcan bus node' },
    ],
    icon: 'M6 3v6M10 3v6M14 3v6M18 3v6M4 9h16v5a6 6 0 0 1-6 6h-4a6 6 0 0 1-6-6z',
  },
  {
    id: 'controller',
    label: 'Controller',
    short: 'Radio sticks and switches',
    about: 'Connect your radio controller, check each stick moves the right way, and choose what the switches do.',
    coming: [
      'Choose the receiver type',
      'Move each stick when asked, and the channels map themselves',
      'Signal strength and link quality',
      'Flight modes on switches, and a gamepad as a controller',
    ],
    segment: 'S3',
    icon: 'M6 8h12a4 4 0 0 1 4 4v2a3 3 0 0 1-5.4 1.8L15 14H9l-1.6 1.8A3 3 0 0 1 2 14v-2a4 4 0 0 1 4-4zM7 10v4M5 12h4M16 11h.01M18 13h.01',
  },
  {
    id: 'sensors',
    label: 'Sensors',
    short: 'Frame, level and compass',
    about: 'Tell the drone its shape and which way the board faces, then calibrate its sensors so it knows which way is up.',
    coming: [
      'Frame type and board direction',
      'Accelerometer, level and compass calibration, with pictures',
      'Live sensor graphs',
      'Flow sensor and rangefinder setup with a live check',
    ],
    segment: 'S2',
    icon: 'M12 2v4M12 18v4M2 12h4M18 12h4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 11v2',
  },
  {
    id: 'safety',
    label: 'Safety',
    short: 'Failsafes and battery',
    about: 'Decide what the drone does when something goes wrong, like losing the radio or a low battery.',
    coming: [
      'What happens if the radio, the app or the battery runs out',
      'Height limit and kill switch',
      '"Why can\'t I fly?" in plain English, with a fix',
      'Battery sensor setup and a student battery gauge',
    ],
    segment: 'S4',
    icon: 'M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6zM9 12l2 2 4-4',
  },
  {
    id: 'motors',
    label: 'Motors',
    short: 'Motor test and outputs',
    about: 'Spin each motor on its own to check it is in the right place and turns the right way, with props off.',
    coming: [
      'Test one motor at a time, with a picture and a props-off check',
      'Motor order, ESC protocol and idle speed',
      'Servo outputs and the claw',
      'LED strip setup',
    ],
    segment: 'S5',
    icon: 'M12 12m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M12 10c0-4 2-7 4-7s2 3-2 7M14 12c4 0 7 2 7 4s-3 2-7-2M12 14c0 4-2 7-4 7s-2-3 2-7M10 12c-4 0-7-2-7-4s3-2 7 2',
  },
  {
    id: 'summary',
    label: 'Summary',
    short: 'Setup Doctor',
    about: 'See the whole setup at a glance. Setup Doctor checks every page and offers to fix what it finds.',
    coming: [
      'The Penguin baseline in one click',
      'Setup Doctor: runs every check and offers fixes',
      'Every setting, with plain-English names',
    ],
    segment: 'S6',
    icon: 'M9 4h6v3H9zM7 5H5v16h14V5h-2M8 12l2 2 4-4M8 17h8',
  },
];

/**
 * Tools under the page list: they work on every setting at once, so they sit
 * outside the step-by-step order. Built by segment F1 (the settings engine).
 */
export type SetupToolId = 'params' | 'history';

export interface SetupTool {
  id: SetupToolId;
  label: string;
  short: string;
  about: string;
  icon: string;
  search?: PageSearchEntry[];
}

export const SETUP_TOOLS: SetupTool[] = [
  {
    id: 'history',
    label: 'History and backups',
    short: 'Undo, backups, restore',
    about: 'Every change to the drone\'s settings is saved here, so you can undo it. Make a backup before a big change, and restore it any time.',
    icon: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2',
    search: [
      { id: 'history:changes', label: 'Undo a change', words: 'history undo redo changes log' },
      { id: 'history:backup', label: 'Make a backup', words: 'save snapshot', teacherOnly: false },
      { id: 'history:load', label: 'Load a settings file', words: 'import param params mission planner qgroundcontrol restore', teacherOnly: true },
      { id: 'history:baseline', label: 'Compare with the Penguin baseline', words: 'default safe reset', teacherOnly: true },
    ],
  },
  {
    id: 'params',
    label: 'All settings',
    short: 'Every setting, for teachers',
    about: 'Every setting the flight controller has, with what it means. Most of the time the pages above are easier; this list is for the rest.',
    icon: 'M4 6h16M4 12h16M4 18h10',
  },
];

export type SetupView = SetupPageId | SetupToolId;

export function isTool(id: SetupView): id is SetupToolId {
  return SETUP_TOOLS.some((t) => t.id === id);
}

export function setupPage(id: SetupPageId): SetupPage {
  return SETUP_PAGES.find((p) => p.id === id)!;
}

/** The page before or after this one, or null at either end. */
export function neighbour(id: SetupPageId, step: -1 | 1): SetupPage | null {
  const i = SETUP_PAGES.findIndex((p) => p.id === id);
  return SETUP_PAGES[i + step] ?? null;
}

/** Which page a remembered id opens: unknown ids fall back to the first page. */
export function restorePage(saved: string | null): SetupView {
  return SETUP_PAGES.some((p) => p.id === saved) || SETUP_TOOLS.some((t) => t.id === saved)
    ? (saved as SetupView)
    : SETUP_PAGES[0].id;
}
