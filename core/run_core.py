"""Entry point for the bundled Penguin Core program (PyInstaller).

With no console (the desktop app starts Core in the background), Python has
no stdout/stderr, so send output to a log file the teacher can find.
"""
import os
import sys
from pathlib import Path

if sys.stdout is None or sys.stderr is None:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "PenguinLink"
    base.mkdir(parents=True, exist_ok=True)
    log = open(base / "penguin-core.log", "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log

from penguin_core.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
