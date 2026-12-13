import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

SITL_BIN = os.environ.get("PENGUIN_SITL_BIN")


def _wait_port(port, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise RuntimeError("SITL did not open its port")


@pytest.fixture
def sitl():
    """Fresh ArduCopter SITL with a simulated teacher's radio."""
    yield from _sitl(radio=True)


@pytest.fixture
def sitl_no_radio():
    """Fresh ArduCopter SITL with no radio ever bound."""
    yield from _sitl(radio=False)


def _sitl(radio):
    if not SITL_BIN or not Path(SITL_BIN).exists():
        pytest.skip("set PENGUIN_SITL_BIN to an arducopter SITL binary")
    parm = Path(SITL_BIN).parents[3] / "Tools/autotest/default_params/copter.parm"
    work = tempfile.mkdtemp(prefix="sitl-")
    proc = subprocess.Popen(
        [SITL_BIN, "--model", "+", "--speedup", "1", "--defaults", str(parm),
         "-I0", "--home", "-35.363261,149.165230,584,353"],
        cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    # A simulated teacher's radio: SITL reads RC on UDP 5501, as from MAVProxy.
    # Sticks centred, throttle low, mode switch low.
    stop = threading.Event()

    def radio():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        pwm = struct.pack("<8H", 1500, 1500, 1000, 1500, 1000, 1000, 1000, 1000)
        while not stop.is_set():
            sock.sendto(pwm, ("127.0.0.1", 5501))
            time.sleep(0.02)

    if radio:
        threading.Thread(target=radio, daemon=True).start()
    try:
        _wait_port(5760)
        yield "tcp:127.0.0.1:5760"
    finally:
        stop.set()
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(work, ignore_errors=True)
