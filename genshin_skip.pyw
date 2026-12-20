"""Genshin Skip: double-click to run. See README.md.

Needs administrator rights because Genshin runs as administrator, and Windows
blocks input coming from regular programs into it.
"""

import os
import sys

from skipper import engine, i18n, settings, ui, winapi

FROZEN = getattr(sys, "frozen", False)  # True inside the .exe built by build.py


def data_dir():
    """Settings and log live next to the script, or in %APPDATA% for the .exe (which may sit anywhere)."""
    if FROZEN:
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Genshin Skip")
    return os.path.dirname(os.path.abspath(__file__))


DATA_DIR = data_dir()
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
LOG_PATH = os.path.join(DATA_DIR, "genshin_skip.log")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    prefs = settings.load(SETTINGS_PATH)
    if not winapi.is_admin():
        args = [] if FROZEN else [os.path.abspath(__file__)]
        if not winapi.relaunch_as_admin(sys.executable, *args):
            winapi.message_box(i18n.t(prefs["language"], "admin_required"), "Genshin Skip")
        return
    winapi.set_process_dpi_aware()
    engine.LOG_PATH = LOG_PATH
    engine.log(f"Genshin Skip started (admin={winapi.is_admin()}, Windows build {sys.getwindowsversion().build}, "
               f"{'exe' if FROZEN else 'script'})", fresh=True)
    ui.run(prefs, SETTINGS_PATH, LOG_PATH)


if __name__ == "__main__":
    main()
