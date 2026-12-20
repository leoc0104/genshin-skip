"""Tests for Genshin Skip. Windows only; they use hidden test windows and never touch the game.

Run from the repository root:  py -m unittest discover -s tests -v
"""

import ctypes
import os
import queue
import runpy
import struct
import sys
import tempfile
import time
import unittest
import zlib
from ctypes import wintypes
from unittest import mock

if sys.platform != "win32":
    raise unittest.SkipTest("Genshin Skip only runs on Windows")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from skipper import engine, i18n, icon, settings, shapes, winapi  # noqa: E402

user32, kernel32 = winapi.user32, winapi.kernel32
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = (
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = (wintypes.HWND,)
user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

NAMES = {
    winapi.WM_ACTIVATEAPP: "ACTIVATEAPP", winapi.WM_ACTIVATE: "ACTIVATE", winapi.WM_SETFOCUS: "SETFOCUS",
    winapi.WM_KILLFOCUS: "KILLFOCUS", winapi.WM_LBUTTONDOWN: "LDOWN", winapi.WM_LBUTTONUP: "LUP",
    winapi.WM_KEYDOWN: "KEYDOWN", winapi.WM_KEYUP: "KEYUP",
}
FAKE_FOCUS = ["ACTIVATEAPP", "ACTIVATE", "SETFOCUS"]
UNDO_FOCUS = ["KILLFOCUS", "ACTIVATE", "ACTIVATEAPP"]
CLICK_F = ["LDOWN", "LUP", "KEYDOWN", "KEYUP"]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


def _window_proc(hwnd, message, wparam, lparam):
    # Swallow focus messages so the hidden test window never takes real focus.
    if message in (winapi.WM_ACTIVATE, winapi.WM_SETFOCUS, winapi.WM_KILLFOCUS, winapi.WM_ACTIVATEAPP):
        return 0
    return user32.DefWindowProcW(hwnd, message, wparam, lparam)


_WINDOW_PROC = WNDPROC(_window_proc)
_INSTANCE = kernel32.GetModuleHandleW(None)
user32.RegisterClassW(ctypes.byref(WNDCLASSW(
    lpfnWndProc=_WINDOW_PROC, hInstance=_INSTANCE, lpszClassName="GenshinSkipTestWindow")))


class FakeGameWindow:
    """A hidden 800x600 window that records the messages posted to it."""

    def __init__(self):
        self.hwnd = user32.CreateWindowExW(0, "GenshinSkipTestWindow", "test", 0x00C00000,
                                           0, 0, 816, 639, None, None, _INSTANCE, None)

    def received(self):
        names, msg = [], wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), self.hwnd, 0, 0, 1):
            if msg.message in NAMES:
                names.append(NAMES[msg.message])
            user32.DispatchMessageW(ctypes.byref(msg))
        return names

    def close(self):
        user32.DestroyWindow(self.hwnd)


class WindowTests(unittest.TestCase):
    def test_borderless_window_gets_a_taskbar_button_and_minimize(self):
        popup_toolwindow = 0x80000000, winapi.WS_EX_TOOLWINDOW  # how Tk creates a window without title bar
        hwnd = user32.CreateWindowExW(popup_toolwindow[1], "GenshinSkipTestWindow", "test", popup_toolwindow[0],
                                      0, 0, 200, 100, None, None, _INSTANCE, None)
        self.addCleanup(user32.DestroyWindow, hwnd)
        winapi.style_borderless_window(hwnd, border="#9c8a66")
        style, extended = winapi.window_styles(hwnd)
        self.assertTrue(extended & winapi.WS_EX_APPWINDOW)
        self.assertFalse(extended & winapi.WS_EX_TOOLWINDOW)
        self.assertEqual(style & (winapi.WS_MINIMIZEBOX | winapi.WS_SYSMENU), winapi.WS_MINIMIZEBOX | winapi.WS_SYSMENU)
        self.assertFalse(user32.IsWindowVisible(hwnd))

    def test_work_area_is_on_a_monitor(self):
        left, top, right, bottom = winapi.work_area_at_cursor()
        self.assertGreater(right - left, 200)
        self.assertGreater(bottom - top, 200)

    def test_relaunch_quotes_arguments(self):
        calls = []
        fake = lambda *args: calls.append(args) or 42  # noqa: E731
        with mock.patch.object(winapi.shell32, "ShellExecuteW", fake):
            self.assertTrue(winapi.relaunch_as_admin("GenshinSkip.exe"))
            self.assertTrue(winapi.relaunch_as_admin("python.exe", r"C:\My Games\genshin_skip.pyw"))
        self.assertEqual([c[1:4] for c in calls], [("runas", "GenshinSkip.exe", None),
                                                    ("runas", "python.exe", '"C:\\My Games\\genshin_skip.pyw"')])


class IconTests(unittest.TestCase):
    def test_sparkle_is_gold_in_the_middle_and_blue_at_the_corner(self):
        rows = icon.pixels(32, "#151926", "#d3bc8e")
        self.assertEqual((len(rows), len(rows[0])), (32, 32))
        self.assertEqual(rows[0][0], "#151926")
        self.assertEqual(rows[16][16], "#d3bc8e")

    def test_ico_holds_one_png_per_size(self):
        data = icon.ico_bytes("#151926", "#d3bc8e", sizes=(16, 256))
        self.assertEqual(struct.unpack("<HHH", data[:6]), (0, 1, 2))
        for index, size in enumerate((16, 256)):
            side, _, _, _, _, bits, length, offset = struct.unpack("<BBBBHHII", data[6 + 16 * index:22 + 16 * index])
            self.assertEqual((side, bits), (size % 256, 32))
            image = data[offset:offset + length]
            self.assertTrue(image.startswith(b"\x89PNG"))
            self.assertEqual(struct.unpack(">II", image[16:24]), (size, size))


def decode_png(data):
    """Pixels of an 8-bit RGBA PNG without filters (what shapes.png writes), as rows of (r, g, b, a)."""
    width, height = struct.unpack(">II", data[16:24])
    pos, idat = 8, b""
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        if kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + length]
        pos += 12 + length
    raw, stride = zlib.decompress(idat), width * 4 + 1
    return [[tuple(raw[y * stride + 1 + 4 * x:y * stride + 5 + 4 * x]) for x in range(width)] for y in range(height)]


class ShapeTests(unittest.TestCase):
    FILL, OUTLINE = (0x1f, 0x25, 0x38), (0xd3, 0xbc, 0x8e)

    def test_rounded_rect_is_antialiased(self):
        rows = decode_png(shapes.rounded_rect(60, 40, 12, "#1f2538", "#d3bc8e"))
        self.assertEqual((len(rows), len(rows[0])), (40, 60))
        self.assertEqual(rows[0][0][3], 0)                        # corner outside the curve: transparent
        self.assertEqual(rows[20][30], (*self.FILL, 255))         # middle: fill
        self.assertEqual(rows[20][0], (*self.OUTLINE, 255))       # straight edge: outline
        curve = [rows[y][x][3] for y in range(12) for x in range(12)]
        self.assertTrue(any(0 < a < 255 for a in curve))          # soft edge on the curve
        for y in range(40):                                       # symmetric
            self.assertEqual(rows[y], rows[y][::-1])
            self.assertEqual(rows[y], rows[39 - y])

    def test_odd_sizes_and_circles(self):
        for width, height in [(7, 7), (9, 5), (41, 41), (3, 3)]:
            rows = decode_png(shapes.rounded_rect(width, height, min(width, height) / 2, "#3b4255"))
            self.assertEqual((len(rows), len(rows[0])), (height, width))
            self.assertEqual(rows[height // 2][width // 2], (0x3b, 0x42, 0x55, 255))

    def test_round_button_glyphs(self):
        close = decode_png(shapes.round_button(42, "#151926", "#9c8a66", "#d3bc8e", "close", line=1.75,
                                               glyph_width=2.8, arm=7.35))
        dash = decode_png(shapes.round_button(42, "#151926", "#9c8a66", "#d3bc8e", "minimize", line=1.75,
                                              glyph_width=2.8, arm=7.35))
        self.assertEqual(close[21][21][:3], (0xd3, 0xbc, 0x8e))  # the cross meets in the middle
        self.assertEqual(dash[21][15][:3], (0xd3, 0xbc, 0x8e))   # the dash runs across the middle
        self.assertEqual(dash[15][21][:3], (0x15, 0x19, 0x26))   # and nowhere above it
        self.assertEqual(close[0][0][3], 0)
        diagonal = [close[y][x][:3] for y in range(10, 32) for x in range(10, 32)]
        self.assertTrue(any(c not in ((0xd3, 0xbc, 0x8e), (0x15, 0x19, 0x26)) for c in diagonal))  # soft


class EntryTests(unittest.TestCase):
    def load_entry(self, frozen):
        with mock.patch.object(sys, "frozen", frozen, create=True), \
                mock.patch.dict(os.environ, {"APPDATA": r"C:\Users\Someone\AppData\Roaming"}):
            return runpy.run_path(os.path.join(REPO, "genshin_skip.pyw"), run_name="entry_test")

    def test_script_keeps_its_files_next_to_it(self):
        self.assertEqual(self.load_entry(False)["SETTINGS_PATH"], os.path.join(REPO, "settings.json"))

    def test_exe_keeps_its_files_in_appdata(self):
        entry = self.load_entry(True)
        self.assertEqual(entry["LOG_PATH"], r"C:\Users\Someone\AppData\Roaming\Genshin Skip\genshin_skip.log")


class StructTests(unittest.TestCase):
    def test_input_struct_matches_windows(self):
        self.assertEqual(ctypes.sizeof(winapi.INPUT), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


class EngineTests(unittest.TestCase):
    CENTER = ((500, 400), (500, 400))
    AWAY = ((2500, 400), (500, 400))

    def setUp(self):
        self.game = FakeGameWindow()
        self.addCleanup(self.game.close)
        self.spammer = engine.Spammer(start_thread=False)
        self.spammer.start()
        self.clip = None
        self.cursor = self.CENTER
        self.foreground = None
        self.release = mock.Mock()
        for name, value in {
            "cursor_clip_rect": lambda: self.clip,
            "cursor_and_center": lambda hwnd: self.cursor,
            "release_cursor": self.release,
            "foreground_window": lambda: self.foreground,
        }.items():
            patcher = mock.patch.object(winapi, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def press(self, times=1):
        return [self.spammer.press_once(self.game.hwnd) for _ in range(times)][-1]

    def test_background_fakes_focus_once_then_only_presses(self):
        self.assertEqual(self.press(), "sending")
        self.assertEqual(self.game.received(), FAKE_FOCUS + CLICK_F)
        self.assertEqual(self.press(3), "sending")
        self.assertEqual(self.game.received(), CLICK_F * 3)
        self.assertEqual(self.spammer.presses, 4)

    def test_fakes_focus_again_after_game_was_in_front(self):
        self.press()
        self.game.received()
        self.foreground = self.game.hwnd
        self.press()
        self.assertEqual(self.game.received(), CLICK_F)
        self.foreground = None
        self.press()
        self.assertEqual(self.game.received(), FAKE_FOCUS + CLICK_F)

    def test_cursor_resting_at_center_keeps_running(self):
        self.assertEqual(self.press(5), "sending")
        self.assertTrue(self.spammer.active.is_set())

    def test_cursor_lock_means_dialogue_ended(self):
        self.press()
        self.game.received()
        self.clip = (960, 540, 960, 540)
        self.assertEqual(self.press(), "stopped")
        self.assertFalse(self.spammer.active.is_set())
        self.assertEqual(self.spammer.stop_reason, "dialogue_ended")
        self.assertEqual(self.game.received(), UNDO_FOCUS)
        self.release.assert_called()

    def test_single_window_clip_is_released_and_keeps_running(self):
        self.clip = (0, 0, 1920, 1080)
        self.press()
        self.clip = None
        self.assertEqual(self.press(), "sending")
        self.assertTrue(self.spammer.active.is_set())
        self.release.assert_called_once()

    def test_insistent_clip_stops(self):
        self.clip = (0, 0, 1920, 1080)
        self.assertEqual(self.press(3), "stopped")
        self.assertEqual(self.spammer.stop_reason, "mouse_grab")

    def test_cursor_pulled_back_twice_stops(self):
        positions = iter([self.AWAY, self.CENTER, self.AWAY, self.CENTER])
        with mock.patch.object(winapi, "cursor_and_center", lambda hwnd: next(positions)):
            self.assertEqual(self.press(4), "stopped")
        self.assertEqual(self.spammer.stop_reason, "mouse_pull")

    def test_focus_mode_pauses_while_game_is_behind(self):
        self.spammer.configure(mode=engine.MODE_FOCUS)
        self.assertEqual(self.press(), "paused")
        self.assertEqual(self.game.received(), [])

    def test_waits_for_the_game(self):
        self.assertEqual(self.spammer.press_once(None), "waiting")

    def test_release_undoes_fake_focus(self):
        self.press()
        self.game.received()
        self.spammer.release_game(self.game.hwnd)
        self.assertEqual(self.game.received(), UNDO_FOCUS)
        self.spammer.release_game(self.game.hwnd)
        self.assertEqual(self.game.received(), [], "undo only once")

    def test_configure_clamps_interval_and_ignores_unknown_values(self):
        self.spammer.configure(mode="nope", action="nope", interval_ms=5)
        self.assertEqual((self.spammer.mode, self.spammer.action, self.spammer.interval_ms),
                         (engine.MODE_BACKGROUND, "click_f", engine.MIN_INTERVAL_MS))


class HotkeyListenerTests(unittest.TestCase):
    MODS = winapi.MOD_CONTROL | winapi.MOD_ALT | winapi.MOD_SHIFT  # nobody uses Ctrl+Alt+Shift+F2x
    F21, F22, F23 = 0x84, 0x85, 0x86

    def test_register_change_and_taken(self):
        events = queue.Queue()
        listener = engine.HotkeyListener(events, self.F23, self.MODS)
        self.addCleanup(listener.suspend)
        self.assertEqual(events.get(timeout=2), ("hotkey", True, self.F23, self.MODS))

        listener.set(self.F22, self.MODS)
        self.assertEqual(events.get(timeout=2), ("hotkey", True, self.F22, self.MODS))

        self.assertTrue(user32.RegisterHotKey(None, 77, self.MODS, self.F21))
        self.addCleanup(user32.UnregisterHotKey, None, 77)
        listener.set(self.F21, self.MODS)
        self.assertEqual(events.get(timeout=2), ("hotkey", False, self.F21, self.MODS))
        self.assertEqual((listener.vk, listener.mods), (self.F22, self.MODS), "keeps the previous hotkey")


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "settings.json")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_defaults_when_missing_or_broken(self):
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)
        self.write("{not json")
        self.assertEqual(settings.load(self.path), settings.DEFAULTS)

    def test_round_trip(self):
        prefs = dict(settings.DEFAULTS, language="pt", mode="focus", action="space", interval_ms=150,
                     hotkey_vk=0x75, hotkey_mods=winapi.MOD_CONTROL)
        settings.save(self.path, prefs)
        self.assertEqual(settings.load(self.path), prefs)

    def test_invalid_values_are_ignored(self):
        self.write('{"language": "fr", "mode": 3, "action": "jump", "interval_ms": 99999,'
                   ' "hotkey_vk": true, "hotkey_mods": 0}')
        prefs = settings.load(self.path)
        self.assertEqual(prefs["interval_ms"], engine.MAX_INTERVAL_MS)
        self.assertEqual({k: v for k, v in prefs.items() if k != "interval_ms"},
                         {k: v for k, v in settings.DEFAULTS.items() if k != "interval_ms"})


class TextTests(unittest.TestCase):
    def test_every_language_has_every_string(self):
        for language in i18n.LANGUAGES:
            self.assertEqual(set(i18n.STRINGS[language]), set(i18n.STRINGS["en"]), language)

    def test_placeholders(self):
        self.assertEqual(i18n.t("pt", "sent_count", n=3), "Envios: 3")
        self.assertIn("Ctrl + F8", i18n.t("en", "hotkey_taken", key="Ctrl + F8"))

    def test_hotkey_labels(self):
        self.assertEqual(winapi.hotkey_label(0x77, 0), "F8")
        self.assertEqual(winapi.hotkey_label(0x46, winapi.MOD_CONTROL | winapi.MOD_SHIFT), "Ctrl + Shift + F")
        self.assertEqual(winapi.key_name(0x22), "Page Down")


class StubListener:
    def __init__(self):
        self.calls = []

    def set(self, vk, mods):
        self.calls.append(("set", vk, mods))

    def suspend(self):
        self.calls.append(("suspend",))


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Creating a Tk window can take focus; hand it back to whoever had it.
        cls.previous_foreground = user32.GetForegroundWindow()

    @classmethod
    def tearDownClass(cls):
        user32.SetForegroundWindow(cls.previous_foreground)

    def setUp(self):
        import tkinter as tk
        from skipper import ui

        self.ui = ui
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.prefs_path = os.path.join(tempfile.mkdtemp(), "settings.json")
        self.prefs = dict(settings.DEFAULTS)
        self.spammer = engine.Spammer(start_thread=False)
        self.listener = StubListener()
        self.app = ui.App(self.root, self.prefs, self.prefs_path, "missing.log",
                          spammer=self.spammer, listener=self.listener)

    def click(self, key):
        handler = next(on_click for *_, k, on_click, _wheel in self.app.regions if k == key)
        handler()

    def test_renders_every_state_in_both_languages(self):
        for language in i18n.LANGUAGES:
            self.prefs["language"] = language
            for running, status, reason in [(False, "stopped", None), (True, "sending", None),
                                            (True, "paused", None), (True, "waiting", None),
                                            (True, "error", None), (False, "stopped", "dialogue_ended"),
                                            (False, "stopped", "mouse_grab"), (False, "stopped", "mouse_pull")]:
                (self.spammer.active.set if running else self.spammer.active.clear)()
                self.spammer.status, self.spammer.stop_reason = status, reason
                self.app.capturing = not running
                self.app.hotkey_taken = "F8" if reason else None
                self.app.hotkey_registered = reason is None
                self.app.render()

    def test_clicks_update_engine_and_saved_settings(self):
        self.click("lang:pt")
        self.click("mode:focus")
        self.click("action:space")
        self.click("interval:1")
        saved = settings.load(self.prefs_path)
        self.assertEqual((saved["language"], saved["mode"], saved["action"], saved["interval_ms"]),
                         ("pt", "focus", "space", engine.DEFAULT_INTERVAL_MS + 10))
        self.assertEqual((self.spammer.mode, self.spammer.action), ("focus", "space"))
        self.click("main")
        self.assertTrue(self.spammer.active.is_set())

    def test_picking_a_new_hotkey(self):
        self.click("hotkey")
        self.assertEqual(self.listener.calls, [("suspend",)])
        with mock.patch.object(winapi, "pressed_modifiers", lambda: winapi.MOD_CONTROL):
            self.app.on_key(mock.Mock(keycode=winapi.VK_CONTROL))  # modifiers alone are ignored
            self.app.on_key(mock.Mock(keycode=0x76))
        self.assertEqual(self.listener.calls[-1], ("set", 0x76, winapi.MOD_CONTROL))
        self.app.handle_event(("hotkey", True, 0x76, winapi.MOD_CONTROL))
        self.assertEqual((self.prefs["hotkey_vk"], self.prefs["hotkey_mods"]), (0x76, winapi.MOD_CONTROL))
        self.assertEqual(settings.load(self.prefs_path)["hotkey_vk"], 0x76)

    def test_taken_hotkey_keeps_the_old_one(self):
        self.app.handle_event(("hotkey", False, 0x75, 0))
        self.assertEqual(self.app.hotkey_taken, "F6")
        self.assertTrue(self.app.hotkey_registered)
        self.assertEqual(self.prefs["hotkey_vk"], 0x77)
        self.app.render()

    def test_draws_shapes_as_antialiased_images(self):
        self.app.hover = "close"
        self.app.render()
        kinds = {self.app.canvas.type(item) for item in self.app.canvas.find_all()}
        self.assertFalse(kinds & {"polygon", "oval"}, "Tk draws these without antialiasing")
        slanted = [item for item in self.app.canvas.find_all() if self.app.canvas.type(item) == "line"
                   and (lambda c: c[0] != c[2] and c[1] != c[3])(self.app.canvas.coords(item))]
        self.assertEqual(slanted, [])
        self.assertIn("image", kinds)
        cached = len(self.app.images)
        self.app.render()
        self.assertEqual(len(self.app.images), cached)  # redrawing reuses the images

    def test_window_buttons(self):
        self.app.frame = 0x1234
        with mock.patch.object(winapi, "minimize_window") as minimize:
            self.click("minimize")
        minimize.assert_called_once_with(0x1234)
        with mock.patch.object(self.app, "close") as close:
            self.app.render()
            self.click("close")
        close.assert_called_once_with()

    def test_dragging_empty_space_moves_the_window(self):
        # Dragging must stay inside Tk: entering Windows' own move loop from a Tk callback lets Tk call
        # back into Python while Python waits on that loop, which kills the process (the v1.0.0 crash).
        scale = self.app.scale
        x1, y1, x2, y2 = next(r[:4] for r in self.app.regions if r[4] == "main")
        root = self.root
        with mock.patch.object(root, "winfo_x", return_value=300), mock.patch.object(root, "winfo_y", return_value=200), \
                mock.patch.object(root, "geometry") as geometry, mock.patch.object(self.app.spammer, "start") as start:
            button = mock.Mock(x=(x1 + x2) / 2 * scale, y=(y1 + y2) / 2 * scale, x_root=500, y_root=300)
            self.app.on_click(button)  # a button: it is pressed, the window does not move
            self.app.on_drag(mock.Mock(x_root=560, y_root=330))
            self.app.end_drag(None)
            start.assert_called_once_with()
            geometry.assert_not_called()

            empty = mock.Mock(x=self.ui.WIDTH / 2 * scale, y=4 * scale, x_root=520, y_root=204)
            self.app.on_click(empty)  # grabbed 220, 4 px from the window's corner
            self.app.on_drag(mock.Mock(x_root=570, y_root=234))
            geometry.assert_called_with("+350+230")
            self.app.on_drag(mock.Mock(x_root=-80, y_root=10))  # monitors left of the main one have x < 0
            geometry.assert_called_with("+-300+6")
            self.app.end_drag(None)
            self.app.on_drag(mock.Mock(x_root=900, y_root=900))
            self.assertEqual(geometry.call_count, 2)

    def test_escape_cancels_capture(self):
        self.click("hotkey")
        self.app.on_key(mock.Mock(keycode=winapi.VK_ESCAPE))
        self.assertFalse(self.app.capturing)
        self.assertEqual(self.listener.calls[-1], ("set", 0x77, 0))


if __name__ == "__main__":
    unittest.main()
