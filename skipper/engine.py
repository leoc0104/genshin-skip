"""The skipping engine: finds Genshin, sends clicks/keys, fakes focus and guards the mouse."""

import ctypes
import threading
import time
from collections import deque
from ctypes import wintypes

from . import winapi

VK_F, VK_SPACE = 0x46, 0x20
# action id -> (click?, key). Clicks always go straight to Genshin's window, at its center.
ACTIONS = {
    "click_f": (True, VK_F),
    "click": (True, None),
    "f": (False, VK_F),
    "space": (False, VK_SPACE),
}
MODE_BACKGROUND, MODE_FOCUS = "background", "focus"
MODES = (MODE_BACKGROUND, MODE_FOCUS)

DEFAULT_INTERVAL_MS, MIN_INTERVAL_MS, MAX_INTERVAL_MS = 80, 20, 2000
HOLD_SECONDS = 0.04
# When the game thinks it is focused outside a dialogue it locks the camera by
# confining the cursor to a single point: that means the dialogue is over.
CURSOR_LOCK_MAX_SIZE = 4
# Any other grab only stops the engine if the game insists.
CLIP_EVENTS_TO_STOP, CLIP_WINDOW_SECONDS = 3, 3.0
CENTER_PULLS_TO_STOP, CENTER_WINDOW_SECONDS = 2, 2.0
LOG_EVERY_N_PRESSES = 25
HOTKEY_ID = 1
WM_SET_HOTKEY = winapi.WM_APP + 1

LOG_PATH = None
_log_lock = threading.Lock()
_log_start = time.monotonic()


def log(message, fresh=False):
    if not LOG_PATH:
        return
    line = f"[{time.monotonic() - _log_start:8.2f}s] {message}\n"
    with _log_lock:
        try:
            with open(LOG_PATH, "w" if fresh else "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass


def clamp_interval(ms):
    return min(max(int(ms), MIN_INTERVAL_MS), MAX_INTERVAL_MS)


def tap(send):
    if not send(False):
        return False
    time.sleep(HOLD_SECONDS)
    send(True)
    return True


def _count_recent(events, now, window):
    while events and now - events[0] > window:
        events.popleft()
    return len(events)


class Spammer:
    """Background loop that keeps advancing Genshin's dialogue while active.

    status: "stopped", "waiting" (no game), "paused" (focus mode, game behind),
    "sending" or "error". stop_reason explains an automatic stop:
    "dialogue_ended", "mouse_grab" or "mouse_pull".
    """

    def __init__(self, start_thread=True):
        self.active = threading.Event()
        self.mode = MODE_BACKGROUND
        self.action = "click_f"
        self.interval_ms = DEFAULT_INTERVAL_MS
        self.presses = 0
        self.status = "stopped"
        self.stop_reason = None
        self.game_hwnd = None
        self._last_lookup = 0.0
        self._reset_session()
        if start_thread:
            threading.Thread(target=self._run, daemon=True).start()

    def configure(self, mode=None, action=None, interval_ms=None):
        if mode in MODES:
            self.mode = mode
        if action in ACTIONS:
            self.action = action
        if interval_ms is not None:
            self.interval_ms = clamp_interval(interval_ms)

    def start(self):
        self.stop_reason = None
        self.active.set()

    def stop(self):
        self.active.clear()

    def _reset_session(self):
        self._was_in_front = None
        self._faked = False
        self._was_at_center = True  # a cursor resting at the center (normal in dialogue) is not a pull
        self._clip_events = deque()
        self._center_pulls = deque()

    def _refresh_game_window(self):
        hwnd = self.game_hwnd
        stale = time.monotonic() - self._last_lookup > 1.5
        if stale or not hwnd or not winapi.user32.IsWindow(hwnd):
            self.game_hwnd = winapi.find_game_window()
            self._last_lookup = time.monotonic()
            if self.game_hwnd != hwnd:
                if self.game_hwnd:
                    width, height = winapi.client_size(self.game_hwnd)
                    log(f"Genshin found: {winapi.describe_window(self.game_hwnd)}, client {width}x{height}")
                else:
                    log("Genshin not found")
        return self.game_hwnd

    def _run(self):
        winapi.use_physical_pixels()
        was_active = False
        while True:
            hwnd = self._refresh_game_window()
            if not self.active.is_set():
                if was_active:
                    log(f"Stopped ({self.presses} sends in total)")
                    self.release_game(hwnd)
                    self.status = "stopped"
                    was_active = False
                self.active.wait(1.0)
                continue
            if not was_active:
                was_active = True
                self._reset_session()
                log(f"Started: mode={self.mode}, action={self.action}, interval={self.interval_ms}ms, "
                    f"screens={winapi.virtual_screen()}, "
                    f"foreground: {winapi.describe_window(winapi.foreground_window())}")
            self.status = self.press_once(hwnd)
            time.sleep(self.interval_ms / 1000)

    def release_game(self, hwnd=None):
        """Undoes the fake focus so Genshin stops believing it is in front."""
        hwnd = hwnd or self.game_hwnd
        if hwnd and self._faked and winapi.foreground_window() != hwnd:
            winapi.fake_focus(hwnd, False)
            log("Fake focus undone")
        self._faked = False

    def _mouse_guard(self, hwnd):
        """Frees the mouse if the game grabs it; returns a stop reason when it should stop."""
        now = time.monotonic()
        clip = winapi.cursor_clip_rect()
        if clip:
            winapi.release_cursor()
            left, top, right, bottom = clip
            if right - left <= CURSOR_LOCK_MAX_SIZE and bottom - top <= CURSOR_LOCK_MAX_SIZE:
                log(f"Game locked the cursor at {clip}: the dialogue is over")
                return "dialogue_ended"
            self._clip_events.append(now)
            log(f"Game confined the cursor to {clip} (screens {winapi.virtual_screen()}); released it")
        cursor, center = winapi.cursor_and_center(hwnd)
        at_center = abs(cursor[0] - center[0]) <= 1 and abs(cursor[1] - center[1]) <= 1
        if at_center and not self._was_at_center:
            self._center_pulls.append(now)
            log(f"Cursor pulled back to Genshin's center {center}")
        self._was_at_center = at_center
        if _count_recent(self._clip_events, now, CLIP_WINDOW_SECONDS) >= CLIP_EVENTS_TO_STOP:
            return "mouse_grab"
        if _count_recent(self._center_pulls, now, CENTER_WINDOW_SECONDS) >= CENTER_PULLS_TO_STOP:
            return "mouse_pull"
        return None

    def _auto_stop(self, hwnd, reason):
        self.active.clear()
        self.release_game(hwnd)
        winapi.release_cursor()
        self.stop_reason = reason
        log(f"STOPPED AUTOMATICALLY: {reason}")
        return "stopped"

    def press_once(self, hwnd):
        click, vk = ACTIONS[self.action]
        if not hwnd:
            return "waiting"
        foreground = winapi.foreground_window()
        in_front = foreground == hwnd
        if in_front != self._was_in_front:
            log("Genshin is in front" if in_front
                else f"Genshin went to the background; foreground: {winapi.describe_window(foreground)}")
            self._was_in_front = in_front
        if self.mode == MODE_FOCUS:
            if not in_front:
                return "paused"
            send_key = lambda up: winapi.send_global(vk, up)
        else:
            if in_front:
                self._faked = False
            else:
                reason = self._mouse_guard(hwnd)
                if reason:
                    return self._auto_stop(hwnd, reason)
                if not self._faked:
                    winapi.fake_focus(hwnd, True)
                    self._faked = True
                    log("Fake focus sent to Genshin")
            send_key = lambda up: winapi.post_key(hwnd, vk, up)
        ok = True
        if click:
            ok = tap(lambda up: winapi.post_click(hwnd, up)) and ok
        if vk is not None:
            ok = tap(send_key) and ok
        if not ok:
            log(f"Send failed (error {ctypes.get_last_error()})")
            return "error"
        self.presses += 1
        if self.presses % LOG_EVERY_N_PRESSES == 0:
            log(f"{self.presses} sends (Genshin {'in front' if in_front else 'in the background'})")
        return "sending"


class HotkeyListener:
    """Owns the global start/stop hotkey on its own thread.

    Results arrive on `events` as ("hotkey", ok, vk, mods); presses as ("toggle",).
    """

    def __init__(self, events, vk, mods):
        self.events = events
        self.vk, self.mods = vk, mods
        self._thread_id = 0
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), daemon=True).start()
        ready.wait(2.0)

    def set(self, vk, mods):
        """Switches to a new hotkey; if it is taken, the previous one stays."""
        winapi.user32.PostThreadMessageW(self._thread_id, WM_SET_HOTKEY, vk, mods)

    def suspend(self):
        """Frees the hotkey while the user picks a new one."""
        winapi.user32.PostThreadMessageW(self._thread_id, WM_SET_HOTKEY, 0, 0)

    def _register(self, vk, mods):
        winapi.user32.UnregisterHotKey(None, HOTKEY_ID)
        if not vk:
            return True
        return bool(winapi.user32.RegisterHotKey(None, HOTKEY_ID, mods | winapi.MOD_NOREPEAT, vk))

    def _run(self, ready):
        self._thread_id = winapi.kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        # Creates this thread's message queue before anyone posts to it.
        winapi.user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, winapi.PM_NOREMOVE)
        ready.set()
        ok = self._register(self.vk, self.mods)
        if not ok:
            log(f"Hotkey {winapi.hotkey_label(self.vk, self.mods)} is taken by another program")
        self.events.put(("hotkey", ok, self.vk, self.mods))
        while winapi.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == winapi.WM_HOTKEY:
                self.events.put(("toggle",))
            elif msg.message == WM_SET_HOTKEY:
                vk, mods = msg.wParam, msg.lParam
                if not vk:
                    self._register(0, 0)
                elif self._register(vk, mods):
                    self.vk, self.mods = vk, mods
                    log(f"Hotkey set to {winapi.hotkey_label(vk, mods)}")
                    self.events.put(("hotkey", True, vk, mods))
                else:
                    log(f"Hotkey {winapi.hotkey_label(vk, mods)} is taken by another program")
                    self._register(self.vk, self.mods)
                    self.events.put(("hotkey", False, vk, mods))
