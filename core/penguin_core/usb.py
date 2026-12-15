"""What is plugged into this computer: serial ports and USB devices, named.

Designed from the source tools:
  * QGroundControl (Comms/Serial/USBBoardInfo.json, QGCSerialPortInfo,
    SerialAutoConnect): a table of USB vendor/product IDs sorts each port into
    a board class (flight controller, SiK radio, RTK GPS); bootloader ports are
    skipped; only one interface per physical device is used; a new port waits
    a moment to settle before auto-connect opens it; 115200 baud for USB,
    57600 for SiK radios.
  * Betaflight Configurator (js/protocols/devices.ts): the MCU vendors a flight
    controller enumerates as, DFU (flashing mode) IDs, and plain USB-to-serial
    adapters, which are as often a GPS or a receiver as a flight controller,
    so they are never picked automatically.
  * Mission Planner (Utilities/BoardDetect.cs): ArduPilot ChibiOS boards
    (1209:5740) and the STM32 DFU bootloader (0483:DF11).
  * ArduPilot (hwdef): a ChibiOS board's USB product string is its board name,
    and its bootloader's ends in "-BL".
Penguin Link adds the Raspberry Pi's USB gadget, Windows devices with no
driver (what ImpulseRC's Driver Fixer looks for), and plain-English names.
"""
from __future__ import annotations

import logging
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# kinds of port, best first for auto-connect
FLIGHT_CONTROLLER = "flight_controller"
BOOTLOADER = "bootloader"  # ArduPilot/PX4 bootloader: the board is starting or being flashed
DFU = "dfu"  # STM32 flashing mode: no serial port at all
RADIO = "radio"  # SiK telemetry radio
PI = "pi"  # Raspberry Pi in USB gadget mode
GPS = "gps"
ADAPTER = "serial_adapter"  # USB-to-serial cable or chip: could be anything
OTHER = "other"

# (vendor, product or None for any) -> (kind, name, firmware guess)
USB_IDS: list[tuple[int, int | None, str, str, str | None]] = [
    # ArduPilot ChibiOS (Mission Planner BoardDetect, QGC USBBoardInfo)
    (0x1209, 0x5740, FLIGHT_CONTROLLER, "ArduPilot flight controller", "ardupilot"),
    (0x1209, 0x5741, BOOTLOADER, "ArduPilot bootloader", "ardupilot"),
    (0x2DAE, None, FLIGHT_CONTROLLER, "CubePilot flight controller", None),
    (0x3162, None, FLIGHT_CONTROLLER, "Holybro flight controller", None),
    (0x27AC, None, FLIGHT_CONTROLLER, "VRBrain flight controller", "ardupilot"),
    (0x3185, None, FLIGHT_CONTROLLER, "ARK flight controller", None),
    (0x26AC, None, FLIGHT_CONTROLLER, "Pixhawk flight controller", None),
    (0x1FC9, 0x001C, FLIGHT_CONTROLLER, "NXP FMUK66 flight controller", "px4"),
    (0x16D0, None, FLIGHT_CONTROLLER, "Flight controller", None),
    # STM32 virtual COM port: Betaflight, INAV and some ArduPilot boards
    (0x0483, 0x5740, FLIGHT_CONTROLLER, "STM32 flight controller", None),
    (0x0483, 0x374E, FLIGHT_CONTROLLER, "STM32 Nucleo board", None),
    (0x0483, 0xA32F, FLIGHT_CONTROLLER, "ModalAI flight controller", "px4"),
    (0x0483, 0xA330, FLIGHT_CONTROLLER, "ModalAI flight controller", "px4"),
    # Other MCU makers' virtual COM ports (Betaflight devices.ts)
    (0x2E3C, 0x5740, FLIGHT_CONTROLLER, "AT32 flight controller", "betaflight"),
    (0x314B, 0x5740, FLIGHT_CONTROLLER, "APM32 flight controller", "betaflight"),
    (0x28E9, 0x018A, FLIGHT_CONTROLLER, "GD32 flight controller", "betaflight"),
    (0x3997, 0x5740, FLIGHT_CONTROLLER, "X32 flight controller", "betaflight"),
    (0x396A, 0x1000, FLIGHT_CONTROLLER, "UM32 flight controller", "betaflight"),
    (0x2E8A, 0x0009, FLIGHT_CONTROLLER, "RP2350 flight controller", "betaflight"),
    (0x1A86, 0xE205, FLIGHT_CONTROLLER, "WCH flight controller", "betaflight"),
    # Flashing (DFU) mode: Betaflight devices.ts usb filters
    (0x0483, 0xDF11, DFU, "STM32 in flashing mode (DFU)", None),
    (0x28E9, 0x0189, DFU, "GD32 in flashing mode (DFU)", None),
    (0x2E3C, 0xDF11, DFU, "AT32 in flashing mode (DFU)", None),
    (0x314B, 0x0106, DFU, "APM32 in flashing mode (DFU)", None),
    (0x2E8A, 0x000F, DFU, "RP2350 in flashing mode", None),
    (0x3997, 0xDF11, DFU, "X32 in flashing mode (DFU)", None),
    (0x396A, 0xDF00, DFU, "UM32 in flashing mode (DFU)", None),
    (0x1A86, 0xE204, DFU, "WCH in flashing mode (DFU)", None),
    # Telemetry radios (QGC USBBoardInfo)
    (0x0403, 0x6015, RADIO, "SiK telemetry radio", None),
    (0x10C4, 0xEA60, RADIO, "Telemetry radio or older flight controller", None),
    # GPS (QGC USBBoardInfo)
    (0x1546, None, GPS, "u-blox GPS", None),
    (0x152A, 0x85C0, GPS, "Septentrio GPS", None),
    # Raspberry Pi in USB gadget mode (Linux USB gadget defaults)
    (0x1D6B, 0x0104, PI, "Raspberry Pi (drone computer) over USB", None),
    (0x0525, 0xA4A7, PI, "Raspberry Pi (drone computer) over USB", None),
    (0x0525, 0xA4A2, PI, "Raspberry Pi (drone computer) over USB", None),
    # Plain USB-to-serial chips (Betaflight devices.ts)
    (0x0403, None, ADAPTER, "FTDI USB-to-serial adapter", None),
    (0x067B, None, ADAPTER, "Prolific USB-to-serial adapter", None),
    (0x10C4, None, ADAPTER, "Silicon Labs USB-to-serial adapter", None),
    (0x1A86, None, ADAPTER, "CH340 USB-to-serial adapter", None),
    (0x04D8, None, ADAPTER, "Microchip USB-to-serial adapter", None),
    (0x303A, None, ADAPTER, "ESP32 board", None),
]


@dataclass
class Port:
    """One serial port (or USB device) and what we think it is."""

    device: str  # COM5, /dev/ttyACM0; "usb:0483:df11" for a device with no port
    kind: str
    name: str  # plain English: "ArduPilot flight controller"
    board: str = ""  # board name from the USB product string, when it has one
    firmware: str | None = None  # guess: ardupilot, px4, betaflight
    vid: int | None = None
    pid: int | None = None
    serial_number: str = ""
    manufacturer: str = ""
    product: str = ""
    description: str = ""
    location: str = ""
    primary: bool = True  # first interface of its physical device
    has_port: bool = True  # False: USB device with no serial port (DFU, no driver)
    driver_problem: int = 0  # Windows device-manager problem code (28 = no driver)

    @property
    def usb_id(self) -> str:
        return f"{self.vid:04x}:{self.pid:04x}" if self.vid is not None and self.pid is not None else ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["usb_id"] = self.usb_id
        return d


def classify(vid: int | None, pid: int | None, manufacturer: str = "", product: str = "", description: str = "") -> tuple[str, str, str | None]:
    """(kind, plain name, firmware guess) for one USB device."""
    text = f"{manufacturer} {product} {description}"
    kind, name, fw = OTHER, "Serial port", None
    if vid is not None:
        for v, p, k, n, f in USB_IDS:
            if v == vid and (p is None or p == pid):
                kind, name, fw = k, n, f
                break
        else:
            name = "USB serial device"
    # ArduPilot and PX4 bootloaders say so in their product string (QGC isBootloader).
    if kind == FLIGHT_CONTROLLER and re.search(r"(-BL\b|\bBL\b)", product or description):
        kind, name = BOOTLOADER, "Flight controller bootloader"
    if re.search(r"\bArduPilot\b", manufacturer, re.I) and kind in (OTHER, FLIGHT_CONTROLLER):
        kind, fw = FLIGHT_CONTROLLER, "ardupilot"
        name = "ArduPilot flight controller"
    if re.search(r"betaflight", text, re.I):
        fw = "betaflight"
        if kind == FLIGHT_CONTROLLER:
            name = "Betaflight flight controller"
    elif re.search(r"\bINAV\b", text):
        fw = "inav"
    elif re.search(r"\bPX4\b", text) and kind in (FLIGHT_CONTROLLER, BOOTLOADER, OTHER):
        fw = "px4"
        if kind == OTHER:
            kind, name = FLIGHT_CONTROLLER, "PX4 flight controller"
    return kind, name, fw


def board_from_product(product: str, kind: str) -> str:
    """ArduPilot ChibiOS boards use the board name as the USB product string
    ("MatekH743", "CubeOrange-BL"). Generic strings are not board names."""
    p = (product or "").strip()
    if not p or kind not in (FLIGHT_CONTROLLER, BOOTLOADER):
        return ""
    if re.search(r"virtual|com ?port|serial|stm32|usb|cdc|gadget", p, re.I):
        return ""
    return re.sub(r"-BL$", "", p)


def _from_pyserial() -> list[Port]:
    try:
        from serial.tools import list_ports
    except ImportError:
        log.warning("pyserial is missing: can't list serial ports")
        return []
    out = []
    for p in list_ports.comports():
        if p.device.startswith("/dev/ttyS") and p.vid is None:
            continue  # built-in motherboard ports nobody plugs a drone into
        kind, name, fw = classify(p.vid, p.pid, p.manufacturer or "", p.product or "", p.description or "")
        out.append(Port(
            device=p.device, kind=kind, name=name, firmware=fw,
            board=board_from_product(p.product or "", kind),
            vid=p.vid, pid=p.pid, serial_number=p.serial_number or "",
            manufacturer=p.manufacturer or "", product=p.product or "",
            description=p.description if p.description and p.description != "n/a" else "",
            location=p.location or "",
        ))
    return out


def _linux_usb(sys_root: Path = Path("/sys/bus/usb/devices")) -> list[Port]:
    """USB devices with no serial port that we care about (DFU mode)."""
    out = []
    if not sys_root.exists():
        return out
    for d in sys_root.iterdir():
        try:
            vid = int((d / "idVendor").read_text().strip(), 16)
            pid = int((d / "idProduct").read_text().strip(), 16)
        except (OSError, ValueError):
            continue
        kind, name, fw = classify(vid, pid)
        if kind != DFU:
            continue
        product = (d / "product").read_text().strip() if (d / "product").exists() else ""
        out.append(Port(device=f"usb:{vid:04x}:{pid:04x}:{d.name}", kind=kind, name=name, firmware=fw,
                        vid=vid, pid=pid, product=product, location=d.name, has_port=False))
    return out


def _windows_usb() -> list[Port]:
    """USB devices Windows lists, for DFU mode and devices with no driver
    (Device Manager's problem code 28). Uses SetupAPI through ctypes."""
    import ctypes
    from ctypes import wintypes

    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    cfgmgr = ctypes.WinDLL("cfgmgr32")

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", ctypes.c_byte * 16),
                    ("DevInst", wintypes.DWORD), ("Reserved", ctypes.c_void_p)]

    DIGCF_PRESENT, DIGCF_ALLCLASSES = 0x2, 0x4
    SPDRP_DEVICEDESC, SPDRP_HARDWAREID = 0, 1
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiEnumDeviceInfo.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVINFO_DATA), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    handle = setupapi.SetupDiGetClassDevsW(None, "USB", None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
    if not handle or handle == ctypes.c_void_p(-1).value:
        return []
    out: list[Port] = []
    try:
        i = 0
        while True:
            info = SP_DEVINFO_DATA()
            info.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
            if not setupapi.SetupDiEnumDeviceInfo(handle, i, ctypes.byref(info)):
                break
            i += 1

            def prop(code: int) -> str:
                buf = ctypes.create_unicode_buffer(1024)
                if setupapi.SetupDiGetDeviceRegistryPropertyW(handle, ctypes.byref(info), code, None, buf, ctypes.sizeof(buf), None):
                    return buf.value
                return ""

            m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", prop(SPDRP_HARDWAREID), re.I)
            if not m:
                continue
            vid, pid = int(m[1], 16), int(m[2], 16)
            status, problem = wintypes.ULONG(), wintypes.ULONG()
            cfgmgr.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), info.DevInst, 0)
            kind, name, fw = classify(vid, pid, product=prop(SPDRP_DEVICEDESC))
            if kind == DFU or (problem.value and kind not in (OTHER, ADAPTER)):
                out.append(Port(device=f"usb:{vid:04x}:{pid:04x}:{i}", kind=kind, name=name, firmware=fw,
                                vid=vid, pid=pid, description=prop(SPDRP_DEVICEDESC), has_port=False,
                                driver_problem=problem.value))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(handle)
    return out


def mark_primary(ports: list[Port]) -> list[Port]:
    """One interface per physical device (QGC isPrimaryInterface): ArduPilot
    boards with two USB ports show up twice (MAVLink and SLCAN)."""
    seen: set[tuple] = set()
    for p in sorted(ports, key=lambda p: (p.location, p.device)):
        key = (p.vid, p.pid, p.serial_number) if p.serial_number else None
        p.primary = key is None or key not in seen
        if key:
            seen.add(key)
    return ports


ORDER = [FLIGHT_CONTROLLER, BOOTLOADER, DFU, RADIO, PI, ADAPTER, GPS, OTHER]


def list_ports() -> list[Port]:
    """Everything plugged in that might be a drone, best first."""
    ports = _from_pyserial()
    try:
        if sys.platform.startswith("linux"):
            ports += _linux_usb()
        elif sys.platform == "win32":
            extra = _windows_usb()
            have = {(p.vid, p.pid) for p in ports}
            ports += [p for p in extra if not p.has_port and ((p.vid, p.pid) not in have or p.driver_problem)]
    except Exception:  # a USB scan problem must never stop the port list
        log.debug("USB scan failed", exc_info=True)
    mark_primary(ports)
    return sorted(ports, key=lambda p: (ORDER.index(p.kind) if p.kind in ORDER else 99, not p.primary, p.device))


def is_auto_candidate(p: Port) -> bool:
    """Auto-connect opens flight controllers and telemetry radios only, one
    interface per board, never a bootloader or a plain USB-serial cable."""
    return p.has_port and p.primary and p.kind in (FLIGHT_CONTROLLER, RADIO) and not p.driver_problem


def needs_dialout() -> bool:
    """Linux: may this user open serial ports? (The dialout group.)"""
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        return False
    try:
        import grp

        groups = {grp.getgrgid(g).gr_name for g in os.getgroups()}
    except (ImportError, KeyError):
        return False
    return not ({"dialout", "uucp"} & groups)


__all__ = ["Port", "classify", "list_ports", "is_auto_candidate", "board_from_product", "mark_primary", "needs_dialout"]
