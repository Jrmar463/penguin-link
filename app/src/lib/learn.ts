// "Learn more": short, kid-level explanations of the words the app uses,
// plus a note for teachers (shown in Teacher view). Help cards, settings and
// pages point at an entry by its id. Page segments add the words their page
// needs here (one small, named addition per segment).

export type LearnEntry = {
  /** The word or question, as a student would ask it. */
  title: string;
  /** Two or three short sentences for a smart 10-year-old. */
  kid: string;
  /** What a teacher who is new to drones should know or say. */
  teacher?: string;
  /** Other words people search for. */
  words?: string;
};

export const LEARN: Record<string, LearnEntry> = {
  'flight-controller': {
    title: 'Flight controller',
    kid: "The drone's brain. It is a small board that reads its sensors hundreds of times a second and changes the motor speeds to keep the drone steady.",
    teacher: 'On the Penguin this is the AERO SELFIE H743 running ArduPilot. Penguin Link talks to it through Penguin Core, never directly.',
    words: 'fc brain board ardupilot',
  },
  firmware: {
    title: 'Firmware',
    kid: 'The program that runs on the flight controller. ArduPilot, PX4 and Betaflight are three different firmwares, like three different apps for the same phone.',
    teacher: 'Firmware decides which settings exist. A setting from one firmware means nothing to another.',
  },
  setting: {
    title: 'Setting (parameter)',
    kid: 'A number the flight controller remembers, like how high the drone may go. Changing a setting changes how the drone behaves.',
    teacher: 'ArduPilot calls these parameters and has over a thousand. Every change made in Penguin Link is saved in History, so it can be undone.',
    words: 'parameter param value',
  },
  undo: {
    title: 'Undo and History',
    kid: 'Every time someone changes a setting, Penguin Link writes it down. Undo puts the old number back, so trying things is safe.',
    teacher: 'Make a backup before a lesson. Restoring it puts the whole drone back the way it was.',
    words: 'history backup restore',
  },
  restart: {
    title: 'Why some settings need a restart',
    kid: 'Some settings are only read when the flight controller wakes up, like which port a sensor is on. Restarting is like turning a computer off and on again.',
    teacher: 'Restart only on the ground with the motors off. Penguin Link reconnects by itself afterwards.',
    words: 'reboot',
  },
  arming: {
    title: 'Arming',
    kid: 'Arming turns the motors on, ready to fly. A drone is only dangerous when it is armed, so we check everything first.',
    teacher: 'Treat an armed drone like a running lawn mower. Students stay behind the safety line from the moment it arms.',
    words: 'arm disarm motors on',
  },
  'flight-area': {
    title: 'Flight area (the box)',
    kid: 'An invisible box around the take-off spot. The drone is not allowed to leave it. If you ask it to, it says no.',
    teacher: 'The teacher sets the class box. Students can make their own box smaller, never bigger. Penguin Core checks every move against it.',
    words: 'flight box fence limit area',
  },
  'teacher-pin': {
    title: 'Teacher PIN',
    kid: 'A secret number only the teacher knows. It unlocks flying and changing settings, so nobody changes the drone by accident.',
    teacher: 'Set it in Settings. Student view locks again by itself when you switch back. If you forget it, restart Penguin Core with --pin to set a new one.',
    words: 'password lock unlock code',
  },
  views: {
    title: 'Student and Teacher view',
    kid: 'Student view shows what you need to learn and fly. Teacher view adds the switches that could make the drone unsafe if changed by accident.',
    teacher: 'Teacher view also shows "Teach this" notes and every problem at once. Student view shows one problem at a time.',
    words: 'student teacher mode',
  },
  failsafe: {
    title: 'Failsafe',
    kid: 'A plan for when something goes wrong, like losing the radio or the battery getting low. The drone follows the plan by itself, usually by landing.',
    teacher: 'Failsafes live on the flight controller, so they work even if the laptop or Wi-Fi stops.',
    words: 'safety lost signal',
  },
  'no-controller': {
    title: 'No-controller mode',
    kid: 'Flying with only the app and no radio in a teacher\'s hands. The box gets smaller and the drone goes slower to make up for it.',
    teacher: 'A teacher must keep the Stop page open on a phone. If the app stops talking to the drone, it hovers and then lands.',
    words: 'no radio stop page',
  },
  'stop-page': {
    title: 'The Stop page',
    kid: 'A big red Stop button on the teacher\'s phone. Pressing it makes the drone stop and hover, and pressing again lands it.',
    teacher: 'Open http://<drone address>:8765/stop on a phone on the drone\'s Wi-Fi. It is needed in no-controller mode.',
  },
  battery: {
    title: 'Battery voltage',
    kid: 'Voltage is how much push the battery has left. It drops as you fly. Land when it gets low, because a tired battery can drop fast.',
    teacher: 'For a 4-cell battery, land around 14.0 V. Never store batteries flat.',
    words: 'volts lipo charge',
  },
  port: {
    title: 'Port (UART)',
    kid: 'A plug on the flight controller where another part talks to it, like the receiver or the flow sensor. Each port can do one job at a time.',
    teacher: 'ArduPilot calls them SERIAL1, SERIAL2 and so on. The pad names printed on the board are different, so Penguin Link shows both.',
    words: 'uart serial pad plug',
  },
  'baud-rate': {
    title: 'Baud rate',
    kid: 'How fast two parts talk over a wire. Both ends must use the same speed, or they hear gibberish, like one person talking very fast to someone listening slowly.',
    teacher: "Common speeds: 115200 for many sensors, 921600 for the Penguin's Pi link. The Ports page picks the right one for each device.",
    words: 'baud speed bps',
  },
  'tx-rx': {
    title: 'TX and RX wires',
    kid: 'TX means "talk" and RX means "listen". One part\'s TX wire goes to the other part\'s RX, like a phone\'s speaker going to your ear.',
    teacher: 'TX-to-TX is the most common wiring mistake. Swap the two wires and it usually starts working.',
    words: 'transmit receive wiring',
  },
  receiver: {
    title: 'Receiver',
    kid: 'The small radio on the drone that hears the hand controller. It passes your stick moves to the flight controller.',
    teacher: 'The Penguin uses an RP3 ELRS receiver. It has to be bound to the controller once.',
    words: 'radio rc elrs',
  },
  accelerometer: {
    title: 'Accelerometer',
    kid: 'A sensor that feels which way is down, like the one that turns your phone screen. The drone uses it to stay level.',
    teacher: 'Calibrate it on a flat table. A bad calibration makes the drone drift to one side.',
    words: 'accel level imu',
  },
  compass: {
    title: 'Compass',
    kid: 'A sensor that finds north, like a real compass. Metal and wires nearby can confuse it.',
    teacher: 'Indoors the compass is often unreliable, so the Penguin leans on its flow sensor instead.',
    words: 'mag magnetometer north',
  },
  'flow-sensor': {
    title: 'Flow sensor',
    kid: 'A tiny camera that looks at the floor and feels how fast the floor slides by. It helps the drone hold still indoors where GPS does not work.',
    teacher: 'The Penguin uses an MTF-02P. It needs a patterned floor and some light to work well.',
    words: 'optical flow mtf',
  },
  rangefinder: {
    title: 'Rangefinder',
    kid: 'A sensor that measures how far it is to the floor, using light. It tells the drone its height very exactly.',
    words: 'lidar height sensor distance',
  },
  esc: {
    title: 'ESC',
    kid: 'ESC stands for electronic speed controller. Each motor has one. It turns the flight controller\'s "faster" or "slower" into power for the motor.',
    words: 'speed controller motor',
  },
  baseline: {
    title: 'Penguin baseline',
    kid: 'The safe starting settings for a Penguin drone. If something gets messy, you can compare with the baseline or put it back.',
    teacher: 'The baseline keeps the box small and the failsafes strict. Change it only when you know why.',
    words: 'default safe settings',
  },
  'practice-drone': {
    title: 'Practice drone',
    kid: 'A pretend drone inside the computer. It acts like the real one, so you can try things without anything spinning.',
    teacher: 'Use it to rehearse a lesson. Nothing you do there touches a real drone.',
    words: 'simulator sim fake',
  },
};

/** The entry for an id, or null. */
export function learn(id: string | undefined): LearnEntry | null {
  return (id && LEARN[id]) || null;
}
