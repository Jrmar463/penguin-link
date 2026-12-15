// The shared help card's content: every check, warning or refusal in the app
// says what happened, why it matters, how to fix it (a Fix button when the
// app can do it) and a Learn more line. Students never get a bare red message.
//
// Pages build a Help for their own checks. This file also turns Core's
// refusals (the safety gate's plain sentences) into full help, so a page that
// shows a Core error gets the why and the fix for free.

export type Level = 'stop' | 'warn' | 'info' | 'ok';

/** Things a Fix button can do without the page passing a function. */
export type FixGo = 'teacher' | 'home' | 'fly' | 'history';

export type Fix = {
  label: string;
  /** What the button does. Return false (or a failed reply) to keep the card open. */
  run?: () => unknown;
  /** Or one of the app's own moves. */
  go?: FixGo;
  /** Only a teacher may press it; students see "Ask your teacher". */
  teacherOnly?: boolean;
};

export type Help = {
  /** Stable id, so a list can remember which ones were closed. */
  id?: string;
  level: Level;
  /** What happened, in one plain sentence. */
  what: string;
  /** Why it matters. */
  why?: string;
  /** How to fix it by hand, in order (when there's no Fix button, or as well). */
  steps?: string[];
  fix?: Fix;
  /** A second, gentler choice, like "Save anyway". */
  alt?: Fix;
  /** Details, one line each (for example one line per setting). */
  items?: string[];
  /** A LEARN id (lib/learn.ts) or the explanation itself. */
  learn?: string;
  /** Shown only in Teacher view. */
  teacher?: string;
};

const RANK: Record<Level, number> = { stop: 0, warn: 1, info: 2, ok: 3 };

/** Most important first: stop, then warn, then info. Order is kept inside a level. */
export function byImportance(list: Help[]): Help[] {
  return list
    .map((h, i) => [h, i] as const)
    .sort((a, b) => RANK[a[0].level] - RANK[b[0].level] || a[1] - b[1])
    .map(([h]) => h);
}

type Known = { re: RegExp; help: Omit<Help, 'what' | 'level'> & { level?: Level } };

// Core's refusals (core/penguin_core/gate.py, core.py) with their help.
// Keep the patterns loose: Core's wording may change a little.
const KNOWN: Known[] = [
  {
    re: /teacher to unlock (settings|flying)|Only your teacher/i,
    help: {
      why: 'This drone has a teacher PIN. It keeps settings and flying safe from accidental changes.',
      steps: ['Ask your teacher to switch to Teacher view at the top.', 'They type the PIN, and then try again.'],
      fix: { label: 'Switch to Teacher view', go: 'teacher' },
      learn: 'teacher-pin',
    },
  },
  {
    re: /PIN is not right/i,
    help: {
      why: 'Only the right PIN unlocks Teacher view.',
      steps: ['Check Caps Lock and Num Lock, then type it again.', 'Forgot it? Restart Penguin Core with --pin to set a new one.'],
      learn: 'teacher-pin',
    },
  },
  {
    re: /PIN is 4 to 8 numbers/i,
    help: { why: 'Short PINs are easy to guess, and long ones are easy to forget.', steps: ['Use 4 to 8 numbers, like 2468.'], learn: 'teacher-pin' },
  },
  {
    re: /set when Penguin Core started/i,
    help: {
      why: 'Whoever started Penguin Core gave it a PIN with --pin, and that one wins.',
      steps: ['Restart Penguin Core with a different --pin, or without --pin to set it here.'],
      learn: 'teacher-pin',
    },
  },
  {
    re: /checklist/i,
    help: {
      why: 'The checklist catches loose props, a flat battery and people too close, before the motors start.',
      steps: ['Press Arm to open the pre-flight checklist.', 'Look at each thing, tick it, then arm.'],
      learn: 'arming',
    },
  },
  {
    re: /Stop page/i,
    help: {
      why: 'With no radio controller, the Stop page is the teacher\'s way to stop the drone at any moment.',
      steps: ['A teacher opens http://<drone address>:8765/stop on a phone on the drone\'s Wi-Fi.', 'Keep that page open while flying.'],
      learn: 'stop-page',
    },
  },
  {
    re: /radio controller first/i,
    help: {
      why: 'This drone is set up to need the radio, so a teacher can take over at any time.',
      steps: ['Turn on the radio controller and wait for the receiver light to go solid.'],
      learn: 'receiver',
    },
  },
  {
    re: /outside the flight (box|area)/i,
    help: {
      why: 'The flight area keeps the drone away from walls and people. Core says no to anything outside it.',
      steps: ['Pick a point inside the dashed flight area.', 'Or ask your teacher to make the area bigger.'],
      learn: 'flight-area',
    },
  },
  {
    re: /Height must be|Take-off height/i,
    help: {
      why: 'The flight area has a floor and a ceiling, so the drone stays clear of the ground and the lights.',
      steps: ['Choose a height between the floor limit and the ceiling of the flight area.'],
      learn: 'flight-area',
    },
  },
  {
    re: /Take off before/i,
    help: { why: 'Moves and turns only work in the air.', steps: ['Press Take off first, then try the move again.'], learn: 'arming' },
  },
  {
    re: /Arm the drone/i,
    help: { why: 'The motors are off, so the drone can\'t lift.', steps: ['Press Arm and finish the checklist, then take off.'], learn: 'arming' },
  },
  {
    re: /after landing|motors off|while flying/i,
    help: {
      why: 'Changing things in the air can surprise the pilot, so it waits until the drone is down and the motors are off.',
      steps: ['Land, let the motors stop, then try again.'],
      learn: 'arming',
    },
  },
  {
    re: /doesn't know where it is/i,
    help: {
      why: 'Without a position, a move could go anywhere.',
      steps: ['Wait a few seconds after power-on.', 'Indoors, check the flow sensor can see a patterned, lit floor.'],
      learn: 'flow-sensor',
    },
  },
  {
    re: /Too many commands/i,
    help: { why: 'Core slows down button mashing so the drone gets one clear instruction at a time.', steps: ['Wait a second, then press once.'] },
  },
  {
    re: /Not connected|not connected|No answer/i,
    help: {
      why: 'Penguin Link can\'t reach the drone, so it can\'t check or change anything.',
      steps: ['Check the drone is switched on.', 'Check this laptop is on the drone\'s Wi-Fi (or the USB cable is in).', 'Then pick the drone again on Home.'],
      fix: { label: 'Go to Home', go: 'home' },
      learn: 'flight-controller',
    },
  },
  {
    re: /Battery too low/i,
    help: { why: 'A tired battery can drop suddenly in the air.', steps: ['Swap in a charged battery.'], learn: 'battery' },
  },
];

/** Full help for a message from Core. Unknown messages still get a card, just without the extras. */
export function helpForError(text: string, level: Level = 'warn'): Help {
  const k = KNOWN.find((x) => x.re.test(text));
  return { id: `core:${text}`, level, what: text, ...(k?.help ?? {}), ...(k?.help.level ? { level: k.help.level } : {}) };
}

/** Why a settings problem matters, by the kind Core gives it (settings.py). */
export const SETTING_WHY: Record<string, string> = {
  range: "ArduPilot's own notes say values like this are unusual. Check it is what you meant.",
  moved: 'Something else changed it after this. Undo would replace that newer value.',
  unknown: "This drone's firmware doesn't have it. It may be for a different drone or a feature that is off.",
  readonly: 'The flight controller works this out by itself.',
  whole: 'The flight controller stores it as a whole number.',
  number: 'Settings are always numbers.',
  failed: "The flight controller didn't confirm the change, so it may not have saved.",
};
