// The extra device cards on the Devices workspace (segment F2). A card shows
// when the person added it, or when the drone is already using it.

export type DeviceId = 'wifi' | 'pi' | 'backup' | 'radio' | 'gamepad' | 'camera';

export type DeviceCard = {
  id: DeviceId;
  label: string;
  /** Search words. */
  words: string;
  /** Not built yet: which phase brings it. */
  later?: string;
};

export const DEVICE_CARDS: DeviceCard[] = [
  { id: 'wifi', label: "Drone's Wi-Fi", words: 'wifi wi-fi hotspot network join ssid password switch back' },
  { id: 'pi', label: 'Drone computer over USB', words: 'pi raspberry companion usb gadget ssh setup wifi computer' },
  { id: 'backup', label: 'Backup ground station', words: 'forward mavlink qgroundcontrol qgc mission planner second screen udp copy' },
  { id: 'radio', label: 'Telemetry radio', words: 'sik radio telemetry 915 433 long range', later: 'Phase 4' },
  { id: 'gamepad', label: 'Gamepad', words: 'gamepad joystick xbox controller usb', later: 'Phase 2' },
  { id: 'camera', label: 'Camera', words: 'camera video stream fpv', later: 'Phase 3' },
];

export type InUse = { wifiProfile: boolean; usbPi: boolean; forwarding: boolean };

/** Cards to show, in DEVICE_CARDS order: chosen ones plus ones in use. */
export function shownCards(chosen: readonly string[], use: InUse): DeviceId[] {
  const auto: Record<string, boolean> = { wifi: use.wifiProfile, pi: use.usbPi, backup: use.forwarding };
  return DEVICE_CARDS.filter((c) => !c.later && (chosen.includes(c.id) || auto[c.id])).map((c) => c.id);
}
