"""Genshin Skip: double-click to run. See README.md.

Needs administrator rights because Genshin runs as administrator, and Windows
blocks input coming from regular programs into it.
"""

import os
import sys

from skipper import engine, i18n, settings, ui, winapi

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(HERE, "settings.json")
LOG_PATH = os.path.join(HERE, "genshin_skip.log")


def main():
    prefs = settings.load(SETTINGS_PATH)
    if not winapi.is_admin():
        if not winapi.relaunch_as_admin(sys.executable, os.path.abspath(__file__)):
            winapi.message_box(i18n.t(prefs["language"], "admin_required"), "Genshin Skip")
        return
    winapi.set_process_dpi_aware()
    engine.LOG_PATH = LOG_PATH
    engine.log(f"Genshin Skip started (admin={winapi.is_admin()}, Windows build {sys.getwindowsversion().build})",
               fresh=True)
    ui.run(prefs, SETTINGS_PATH, LOG_PATH)


if __name__ == "__main__":
    main()
