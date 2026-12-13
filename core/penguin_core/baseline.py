"""Flight-controller safety parameters (layer 2: works even if the Pi dies).

These are the values the "Penguin baseline" button will write. They are
checked against ArduCopter 4.6 in the SITL tests. Board-specific values
(serial ports, battery voltages, sensors) come later with the board ID.
"""
from __future__ import annotations

# Always on, radio or not.
COMMON = {
    "FS_GCS_ENABLE": 5,  # lost Core heartbeat -> Land
    "FS_GCS_TIMEOUT": 3,  # seconds
    "FS_CRASH_CHECK": 1,  # disarm if the drone has crashed / flipped
    "FENCE_ENABLE": 1,
    "FENCE_TYPE": 1,  # max altitude (polygon fence comes with the room map)
    "FENCE_ALT_MAX": 2.5,  # m, a little above Core's box so Core hits first
    "FENCE_ACTION": 4,  # Brake, or Land if Brake isn't possible
    "FENCE_MARGIN": 0.5,
}

# With the teacher's radio (framework doc).
WITH_RADIO = {
    "FS_THR_ENABLE": 3,  # lost radio -> Land
}

# No radio: every stop comes over Wi-Fi, so the FC must land by itself fast.
NO_CONTROLLER = {
    "FS_THR_ENABLE": 0,  # no radio to lose; otherwise it would never arm
    "FS_GCS_TIMEOUT": 2,  # shortest ArduPilot allows
    # All arming checks except "RC channels" (bit 64). Everything else stays.
    "ARMING_CHECK": (1 << 20) - 1 - 1 - 64,
    "FENCE_ALT_MAX": 2.0,
}


def safety_params(no_controller: bool) -> dict[str, float]:
    p = dict(COMMON)
    p.update(NO_CONTROLLER if no_controller else WITH_RADIO)
    return p
