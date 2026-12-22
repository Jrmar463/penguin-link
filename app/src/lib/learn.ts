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
  // Connect and devices (segment F2)
  link: {
    title: 'Link (connection)',
    kid: 'The path messages take between the laptop and the drone. It can be a USB cable, Wi-Fi, or a radio. No link means the app can\'t see or steer the drone.',
    teacher: 'Penguin Link talks to the drone through Penguin Core. Core runs on this laptop for USB and the practice drone, and on the Penguin\'s Pi for Wi-Fi.',
    words: 'connect connection connected disconnect usb wifi',
  },
  'usb-port': {
    title: 'USB port name (COM port)',
    kid: 'When you plug in a flight controller, the computer gives it a name, like COM5 on Windows. Penguin Link finds that name for you.',
    teacher: 'The number can change when you use a different USB socket. That is normal. Penguin Link matches the drone by its board, not the number.',
    words: 'com port usb serial device manager ttyacm',
  },
  uart: {
    title: 'UART (serial port on the board)',
    kid: 'A pair of tiny pads on the flight controller, TX and RX, that send and receive messages. Receivers, GPS and the Pi each plug into one.',
    teacher: 'ArduPilot numbers them SERIAL1, SERIAL2... The chip calls them UART7, USART1... The board\'s label (Telem1, GPS) tells you which pads to solder to.',
    words: 'serial uart usart telem port pads',
  },
  // Ports (segment S1)
  'telemetry-radio': {
    title: 'Telemetry radio',
    kid: 'A pair of small radios that send the drone\'s messages to the laptop from far away. One sits on the drone and one plugs into the laptop.',
    teacher: 'The Penguin doesn\'t need one: its Pi and Wi-Fi do this job. Most telemetry radios use 57600.',
    words: 'sik telemetry 57600 mavlink',
  },
  'slow-port': {
    title: 'Fast and slow ports',
    kid: 'Fast ports have a helper in the chip that catches every message. Slow ports don\'t, so at top speed they miss some.',
    teacher: 'The helper is called DMA. A receiver is fine on a slow port. Put the Pi (921600) on a fast one.',
    words: 'dma nodma',
  },
  'flow-control': {
    title: 'Flow control (RTS and CTS)',
    kid: 'Two extra wires that say "wait, I\'m full" and "ok, go on". Most parts don\'t have them and work fine without.',
    teacher: 'Not the same as the flow sensor. ArduPilot\'s setting is BRD_SERn_RTSCTS. Auto is a safe choice; On stops the port if the wires are missing.',
    words: 'rts cts hardware flow control',
  },
  'can-bus': {
    title: 'CAN plug',
    kid: 'A plug where many smart parts share the same two wires. Each part has its own number, so they don\'t mix up messages.',
    teacher: 'ArduPilot uses DroneCAN on it, mostly for GPS and power parts on bigger drones. The Penguin doesn\'t use it.',
    words: 'dronecan can uavcan bus node',
  },
  'board-id': {
    title: 'Board ID',
    kid: 'Every kind of flight controller has its own number, like a model number. The firmware tells Penguin Link the number, and Penguin Link looks up the board.',
    teacher: 'ArduPilot sends it in its AUTOPILOT_VERSION message. Penguin Link has the list for over 260 boards, with every serial port and pin.',
    words: 'board type model hwdef target',
  },
  'flashing-mode': {
    title: 'Flashing mode (DFU and bootloader)',
    kid: 'A special mode for putting new firmware on the flight controller. In this mode it can\'t fly or talk to the app.',
    teacher: 'A board can get stuck in DFU if the BOOT button was held while plugging in, or after a failed flash. Unplug it, wait, and plug it in without touching the button.',
    words: 'dfu bootloader flash firmware update boot button',
  },
  mavlink: {
    title: 'MAVLink and MSP',
    kid: 'The languages drones speak: ArduPilot and PX4 speak MAVLink, and Betaflight speaks MSP. Penguin Core understands both, so the app doesn\'t have to.',
    words: 'protocol msp language',
  },
  'drone-wifi': {
    title: 'The drone\'s own Wi-Fi',
    kid: 'The Penguin\'s little computer makes its own Wi-Fi network. Your laptop joins it to talk to the drone, then goes back to the school Wi-Fi after.',
    teacher: 'While on the drone\'s Wi-Fi, the laptop has no internet. That is expected. Its address is usually 10.42.0.1.',
    words: 'hotspot wifi network join ssid',
  },
  'backup-station': {
    title: 'Backup ground station',
    kid: 'A second program, like QGroundControl or Mission Planner, that watches the same drone. It can see everything but can\'t steer.',
    teacher: 'Penguin Link sends it a copy of the drone\'s messages over UDP. Nothing it sends goes to the drone, so it can\'t get around Penguin Core\'s safety checks. Your radio stays the real backup.',
    words: 'forward forwarding qgroundcontrol mission planner udp copy',
  },
  'usb-gadget': {
    title: 'Drone computer over USB',
    kid: 'The Penguin\'s Raspberry Pi can pretend to be a network cable when you plug it into the laptop. Then you can set it up even before its Wi-Fi works.',
    teacher: 'Install rpi-usb-gadget on the Pi and plug into its USB data port (not the power one). The Pi is then at 10.12.194.1.',
    words: 'pi raspberry gadget usb otg ssh setup',
  },
  driver: {
    title: 'USB driver',
    kid: 'A small program that tells the computer how to talk to a USB thing. Windows 10 and 11 already have the one flight controllers need.',
    teacher: 'If Device Manager shows the board with a yellow mark, Windows has no driver for it. That usually means flashing mode (DFU). Flashing tools install their own driver.',
    words: 'driver windows device manager zadig impulserc winusb',
  },
};

/** The entry for an id, or null. */
export function learn(id: string | undefined): LearnEntry | null {
  return (id && LEARN[id]) || null;
}
