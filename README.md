# Genshin Skip

Keeps advancing Genshin Impact dialogue, even while the game is in the background
and you are using another window or monitor.

## How it works

- It finds Genshin's window and posts clicks and key presses straight to it, so your
  real mouse and keyboard are never touched.
- Genshin ignores input while it knows it is unfocused. After you alt-tab, the tool
  tells only Genshin's window that it is focused again ("fake focus"). Real focus
  never changes.
- When the dialogue ends, the game tries to lock the camera by grabbing the mouse.
  The tool frees your mouse, undoes the fake focus and stops on its own.

## Requirements

- Windows 10 or 11
- Python 3.8+ from python.org (Tkinter included). No extra packages.

## Usage

1. Double-click `genshin_skip.pyw` and accept the administrator prompt. Genshin runs
   as administrator, and Windows blocks input from regular programs into it.
2. Open a dialogue in Genshin and press **F8** (or click **Start**).
3. Alt-tab and use your PC normally.

Windowed or borderless mode is recommended for the game.

| Option | What it does |
| --- | --- |
| Mode | **Background** keeps skipping while you use other windows. **Focused only** pauses whenever Genshin is not the active window. |
| Send | What each tick sends: Click + F, Click, F or Space. |
| Interval | Pause between ticks (mouse wheel works too). |
| Start / stop key | Click the key, then press a new key or combination. |
| EN / PT | Interface language. |

Preferences are saved to `settings.json` and activity is logged to `genshin_skip.log`,
both next to the script.

## Tests

```
py -m unittest discover -s tests -v
```

They only use hidden test windows and never touch the game.

## Disclaimer

Not affiliated with HoYoverse. Automating input may break the game's Terms of
Service; use it at your own risk.
