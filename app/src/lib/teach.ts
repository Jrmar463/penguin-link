// "Teach this" notes: one per screen, for Teacher view. Written for a
// teacher who may be learning alongside the class: what the screen does,
// what to say, and the mistakes students usually make. A Setup page segment
// adds its page's notes as `teach` on its entry in screens/setup/pages.ts.

export type Teach = {
  /** What this screen does, in two sentences. */
  what: string;
  /** Things to say out loud, in order. */
  say: string[];
  /** Common mistakes and how to spot them. */
  mistakes: string[];
  /** Roughly how long it takes with a class. */
  time?: string;
  /** LEARN ids worth opening with the class. */
  words?: string[];
};

export const TEACH: Record<string, Teach> = {
  home: {
    what: 'Pick a saved drone profile, or set up a new drone. A profile keeps the drone\'s address, the class flight area and the markers for this room.',
    say: [
      'Start on the practice drone. It acts like the real one, and nothing spins.',
      'Your profile remembers the room, so you set the flight area once.',
      'Share a profile file to give the whole class the same room setup.',
    ],
    mistakes: [
      'Picking a real drone when the lesson is on the practice drone. The Live drone panel says "Practice drone" when it is the pretend one.',
      'Importing a profile and expecting the drone to change. Importing never changes the drone: a teacher applies the area from Fly.',
    ],
    time: '2 minutes',
    words: ['practice-drone', 'flight-area'],
  },
  fly: {
    what: 'The map of the room, the flight controls and the flight area. Every move is checked by Penguin Core against the area before the drone does it.',
    say: [
      'Point at the dashed box: the drone cannot leave it, even if you ask.',
      'Before arming, we do the checklist out loud, every time.',
      'STOP is always on the right. One press hovers, a second press lands.',
    ],
    mistakes: [
      'Clicking a spot outside the dashed area. The app says no and explains why: let them read the card.',
      'Arming and waiting. The drone turns its motors off after 15 seconds without a take-off.',
      'Changing the area in the air. It is locked until the drone lands.',
    ],
    time: '10 minutes for a first hover',
    words: ['arming', 'flight-area', 'stop-page'],
  },
  setup: {
    what: 'Step-by-step setup of the drone, from wiring to the motor test. Every change is saved in History and can be undone.',
    say: [
      'Go from top to bottom the first time. Each page says what it is for.',
      'Nothing here is permanent: History can undo any change.',
      'Make a backup before the lesson, so you can put everything back at the end.',
    ],
    mistakes: [
      'Changing settings in Student view. Students can look at everything but only a teacher can change it.',
      'Forgetting to restart after a "Restart the drone to finish" message. The change does nothing until then.',
    ],
    words: ['setting', 'undo', 'restart'],
  },
  devices: {
    what: 'How the laptop talks to the drone, which flight controller board it has, and the extras it uses. Plug in the flight controller and Penguin Link finds it, connects and names the board and its ports by itself.',
    say: [
      'Plug the flight controller into the laptop with USB and watch the top bar: it names the board.',
      'The ports table shows every plug on the board and what it does now. We use it when wiring the GPS and the radio.',
      'The drone chip in the top bar switches drones from any screen.',
    ],
    mistakes: [
      'Another program, like Mission Planner or QGroundControl, has the USB port open. Only one program can use it: close the other one.',
      'Using a charge-only USB cable. If nothing shows up, try another cable.',
      'Changing the connection with the motors on. Penguin Link refuses until the drone has landed.',
    ],
    time: '5 minutes',
    words: ['link', 'usb-port', 'uart', 'board-id'],
  },
  'setup/history': {
    what: 'Every settings change, who made it and when, with Undo for each one. Backups save the whole drone in one file.',
    say: [
      'Each line is one change. Undo puts the old values back.',
      'A backup is a snapshot of every setting, like a save point in a game.',
      '"Changed elsewhere" means another tool, like Mission Planner, changed the drone.',
    ],
    mistakes: [
      'Undoing an old change after newer ones touched the same setting. The app warns before replacing the newer value.',
      'Restoring a backup from a different drone. The app warns when the drone does not match.',
    ],
    words: ['undo', 'baseline'],
  },
  'setup/params': {
    what: 'Every setting the flight controller has, with ArduPilot\'s own notes. Changes wait until you review them, then save together as one Undo step.',
    say: [
      'Use the search: "fence height" finds the setting even if you don\'t know its code name.',
      'Yellow means changed but not saved yet. Review shows old and new side by side.',
    ],
    mistakes: [
      'Saving a value outside the usual range without reading the warning card.',
      'Changing a setting that needs a restart and flying before restarting.',
    ],
    words: ['setting', 'restart'],
  },
};

/** Notes for the screen that is open: a Setup page's own notes win, then its workspace's. */
export function teachFor(screen: string, setupView?: string, pageTeach?: Teach): { key: string; teach: Teach } | null {
  if (screen === 'setup' && setupView) {
    if (pageTeach) return { key: `setup/${setupView}`, teach: pageTeach };
    const own = TEACH[`setup/${setupView}`];
    if (own) return { key: `setup/${setupView}`, teach: own };
  }
  return TEACH[screen] ? { key: screen, teach: TEACH[screen] } : null;
}
