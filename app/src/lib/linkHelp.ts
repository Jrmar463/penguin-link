// Help cards for Connect (segment F2). Core names every connection problem
// with a code (core/penguin_core/links.py); this turns each into what
// happened, why it matters, how to fix it and a Learn more line.
import type { Help } from './help';
import type { LinkProblem, UsbPort } from './core.svelte';

/** What a Fix button on a connection card can do. The panel passes these in. */
export type LinkActions = {
  retry?: () => unknown;
  practice?: () => unknown;
  devices?: () => unknown;
};

export function helpForLink(p: LinkProblem, act: LinkActions = {}): Help {
  const base = { id: `link:${p.code}:${p.device}`, what: p.text };
  const retry = act.retry ? { label: 'Try again', run: act.retry } : undefined;
  switch (p.code) {
    case 'busy':
      return {
        ...base, level: 'warn',
        why: 'Only one program can use a USB port at a time.',
        steps: ['Close Mission Planner, QGroundControl, Betaflight Configurator or Arduino.', 'Then press Try again.'],
        fix: retry, learn: 'usb-port',
      };
    case 'permission':
      return {
        ...base, level: 'warn',
        why: 'This computer only lets some users open USB serial ports.',
        steps: ['On Linux, a teacher runs: sudo usermod -aG dialout $USER', 'Log out and back in, then try again.'],
        fix: retry, learn: 'usb-port',
        teacher: 'This only happens on Linux. Windows and macOS need nothing.',
      };
    case 'gone':
    case 'unplugged':
      return {
        ...base, level: 'info',
        why: 'The cable came out, or the board restarted and got a new port name.',
        steps: ['Plug the USB cable back in firmly.', 'Wait for the board\'s lights, then it connects by itself.'],
        fix: retry, learn: 'usb-port',
      };
    case 'silent':
      return {
        ...base, level: 'warn',
        why: 'Something is on this port, but it isn\'t a flight controller talking MAVLink or MSP. It may be a GPS, a receiver, or a board still starting.',
        steps: [
          'Wait five seconds after plugging in, then press Try again.',
          'Use a USB data cable. Some cables only charge.',
          'If it still says nothing, the board may need new firmware.',
        ],
        fix: retry, learn: 'mavlink',
      };
    case 'no_heartbeat':
      return {
        ...base, level: 'warn',
        why: 'The link is open, but no drone has said hello on it.',
        steps: ['Check the drone is switched on.', 'Check the address and port number.', 'On Wi-Fi, check this laptop joined the drone\'s network.'],
        fix: act.devices ? { label: 'Open Devices', run: act.devices } : undefined,
        learn: 'link',
      };
    case 'px4_later':
      return {
        ...base, level: 'info',
        why: 'Penguin Link learns each firmware in turn. ArduPilot (the Penguin) comes first. PX4, like the DEXI 5, gets its own adapter next.',
        steps: ['Use QGroundControl with this drone for now.'],
        learn: 'firmware',
      };
    case 'betaflight_later':
      return {
        ...base, level: 'info',
        why: 'Penguin Link can already read which board this is and its ports. Flying and settings for Betaflight come in a later update.',
        steps: ['Look at the board card below: it names the board and its UARTs.', 'If this is the Penguin, it gets ArduPilot firmware. The card names the matching ArduPilot firmware.'],
        learn: 'firmware',
        teacher: 'Penguin Core opened the port only to ask the board who it is, then let go. Betaflight Configurator can still use it.',
      };
    case 'udp_busy':
      return {
        ...base, level: 'info',
        why: 'Another ground station on this laptop is listening for drones on Wi-Fi, so Penguin Link can\'t listen there too.',
        steps: ['Close QGroundControl or Mission Planner if you want Penguin Link to find the drone.'],
        learn: 'link',
      };
    default:
      return {
        ...base, level: 'warn',
        why: 'Penguin Link couldn\'t open that connection.',
        steps: ['Check the cable or the address, then try again.', 'Or practise on the practice drone.'],
        fix: retry, alt: act.practice ? { label: 'Use the practice drone', run: act.practice } : undefined,
        learn: 'link',
      };
  }
}

/** Things plugged in that need attention, even when nothing is connected. */
export function helpForPort(p: UsbPort): Help | null {
  if (p.driver_problem) {
    return {
      id: `port:driver:${p.usb_id}`, level: 'warn',
      what: `Windows has no driver for "${p.description || p.name}".`,
      why: 'Without a driver, Windows can\'t give the board a port, so nothing can talk to it.',
      steps: [
        'If the board is in flashing mode (DFU), unplug it and plug it in again without holding the BOOT button.',
        'Normal flight controllers need no extra driver on Windows 10 and 11.',
        'Flashing tools (Betaflight Configurator, Mission Planner) install the flashing driver when you flash.',
      ],
      learn: 'driver',
      teacher: `Device Manager shows it with a yellow mark (problem code ${p.driver_problem}). USB ID ${p.usb_id}.`,
    };
  }
  if (p.kind === 'dfu') {
    return {
      id: `port:dfu:${p.usb_id}`, level: 'info',
      what: `A flight controller is in flashing mode (${p.name}).`,
      why: 'In flashing mode it can only take new firmware. It can\'t fly or talk to Penguin Link.',
      steps: ['Unplug it, wait two seconds, and plug it in again without touching the BOOT button.', 'If you are putting new firmware on it, that is fine: carry on in your flashing tool.'],
      learn: 'flashing-mode',
    };
  }
  if (p.kind === 'bootloader') {
    return {
      id: `port:bl:${p.device}`, level: 'info',
      what: `${p.board || 'The flight controller'} is starting up (bootloader on ${p.device}).`,
      why: 'For a few seconds after power-on the board waits for new firmware. Then it starts flying firmware on its own.',
      steps: ['Wait five seconds. It connects by itself when it is ready.'],
      learn: 'flashing-mode',
    };
  }
  return null;
}

/** A plain one-line description of a plugged-in thing. */
export function portLine(p: UsbPort): string {
  const what = p.board ? `${p.name} · ${p.board}` : p.name;
  return p.has_port ? `${what} · ${p.device}` : what;
}
