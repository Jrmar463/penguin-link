"""The adapter Core holds when no drone is connected.

Core always has an adapter, so its loops, the gate and the apps never need a
special case: this one simply says "not connected" to everything.
"""
from __future__ import annotations

from .base import Capabilities, CommandError, Firmware, FirmwareAdapter, VehicleState

NOT_CONNECTED = "No drone is connected"


class NoLinkAdapter(FirmwareAdapter):
    firmware = Firmware.UNKNOWN
    capabilities = Capabilities(False, False, False, False, False, False)
    no_link = True

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def snapshot(self) -> VehicleState:
        return VehicleState(firmware=self.firmware.value)

    def get_params(self) -> dict[str, float]:
        return {}

    def _no(self, *a, **k):
        raise CommandError(NOT_CONNECTED)

    fetch_params = request_param = set_param = set_mode = arm = disarm_on_ground = _no
    takeoff = land = hold = goto_local = set_speed = set_ekf_origin = _no
