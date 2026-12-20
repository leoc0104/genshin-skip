"""Builds dist/GenshinSkip.exe: one file, no Python needed to run it, asks for admin on launch.

Run from the repository folder:  py build.py

PyInstaller is installed into a local .venv folder, so your own Python stays untouched.
"""

import os
import subprocess
import sys
import venv

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, ".venv")
BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")
PYTHON = os.path.join(VENV, "Scripts", "python.exe")


def main():
    if sys.platform != "win32":
        sys.exit("Build on Windows: the .exe has to be made by Windows Python.")
    if not os.path.exists(PYTHON):
        print("Creating .venv ...")
        venv.create(VENV, with_pip=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", os.path.join(ROOT, "requirements-build.txt")], check=True)

    sys.path.insert(0, ROOT)
    from skipper import icon, ui

    os.makedirs(BUILD, exist_ok=True)
    icon_path = os.path.join(BUILD, "icon.ico")
    with open(icon_path, "wb") as file:
        file.write(icon.ico_bytes(ui.BG, ui.GOLD))

    subprocess.run([
        PYTHON, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
        "--onefile",        # a single GenshinSkip.exe
        "--windowed",       # no console window
        "--uac-admin",      # Windows asks for admin on launch (Genshin runs as admin)
        "--name", "GenshinSkip",
        "--icon", icon_path,
        "--distpath", DIST,
        "--workpath", os.path.join(BUILD, "pyinstaller"),
        "--specpath", BUILD,
        os.path.join(ROOT, "genshin_skip.pyw"),
    ], check=True)
    print("Built", os.path.join(DIST, "GenshinSkip.exe"))


if __name__ == "__main__":
    main()
