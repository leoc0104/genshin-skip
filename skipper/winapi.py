"""Thin ctypes layer over the Win32 calls this tool needs (Windows only)."""

import ctypes
import os
import subprocess
from ctypes import wintypes

GAME_EXES = {"genshinimpact.exe", "yuanshen.exe"}
GAME_TITLES = {"Genshin Impact", "原神"}
GAME_WINDOW_CLASS = "UnityWndClass"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC, MAPVK_VK_TO_VSC_EX = 0, 4
WM_ACTIVATE, WM_SETFOCUS, WM_KILLFOCUS, WM_ACTIVATEAPP = 0x0006, 0x0007, 0x0008, 0x001C
WA_INACTIVE, WA_ACTIVE = 0, 1
WM_KEYDOWN, WM_KEYUP, WM_HOTKEY, WM_APP = 0x0100, 0x0101, 0x0312, 0x8000
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
MK_LBUTTON = 0x0001
PM_NOREMOVE = 0
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, VK_ESCAPE = 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x1B
MODIFIER_VKS = {VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MB_ICONWARNING = 0x30
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWA_BORDER_COLOR, DWMWCP_ROUND = 33, 34, 2
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_MINIMIZEBOX, WS_SYSMENU = 0x00020000, 0x00080000
WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = 0x00000080, 0x00040000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x1, 0x2, 0x4, 0x10, 0x20
SW_MINIMIZE = 6
WM_NCLBUTTONDOWN, HTCAPTION = 0x00A1, 2
MONITOR_DEFAULTTONEAREST = 2

NAMED_KEYS = {
    0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x13: "Pause", 0x14: "Caps Lock", 0x20: "Space",
    0x21: "Page Up", 0x22: "Page Down", 0x23: "End", 0x24: "Home", 0x25: "Left", 0x26: "Up",
    0x27: "Right", 0x28: "Down", 0x2C: "Print Screen", 0x2D: "Insert", 0x2E: "Delete",
    0x90: "Num Lock", 0x91: "Scroll Lock",
}

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class _InputUnion(ctypes.Union):
    # MOUSEINPUT is the largest member, so it makes sizeof(INPUT) match Windows.
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
LPRECT, LPPOINT = ctypes.POINTER(wintypes.RECT), ctypes.POINTER(wintypes.POINT)
LPMSG = ctypes.POINTER(wintypes.MSG)

_PROTOTYPES = {
    user32: {
        "SendInput": (wintypes.UINT, (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)),
        "MapVirtualKeyW": (wintypes.UINT, (wintypes.UINT, wintypes.UINT)),
        "GetKeyNameTextW": (ctypes.c_int, (wintypes.LONG, wintypes.LPWSTR, ctypes.c_int)),
        "GetKeyState": (ctypes.c_short, (ctypes.c_int,)),
        "PostMessageW": (wintypes.BOOL, (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
        "PostThreadMessageW": (wintypes.BOOL, (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
        "PeekMessageW": (wintypes.BOOL, (LPMSG, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT)),
        "GetMessageW": (wintypes.BOOL, (LPMSG, wintypes.HWND, wintypes.UINT, wintypes.UINT)),
        "RegisterHotKey": (wintypes.BOOL, (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)),
        "UnregisterHotKey": (wintypes.BOOL, (wintypes.HWND, ctypes.c_int)),
        "EnumWindows": (wintypes.BOOL, (WNDENUMPROC, wintypes.LPARAM)),
        "IsWindow": (wintypes.BOOL, (wintypes.HWND,)),
        "IsWindowVisible": (wintypes.BOOL, (wintypes.HWND,)),
        "GetForegroundWindow": (wintypes.HWND, ()),
        "GetClientRect": (wintypes.BOOL, (wintypes.HWND, LPRECT)),
        "GetWindowRect": (wintypes.BOOL, (wintypes.HWND, LPRECT)),
        "ClientToScreen": (wintypes.BOOL, (wintypes.HWND, LPPOINT)),
        "GetCursorPos": (wintypes.BOOL, (LPPOINT,)),
        "GetClipCursor": (wintypes.BOOL, (LPRECT,)),
        "ClipCursor": (wintypes.BOOL, (LPRECT,)),
        "GetSystemMetrics": (ctypes.c_int, (ctypes.c_int,)),
        "SetThreadDpiAwarenessContext": (ctypes.c_ssize_t, (ctypes.c_ssize_t,)),
        "GetWindowThreadProcessId": (wintypes.DWORD, (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))),
        "GetClassNameW": (ctypes.c_int, (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)),
        "GetWindowTextW": (ctypes.c_int, (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)),
        "MessageBoxW": (ctypes.c_int, (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)),
        "SetWindowPos": (wintypes.BOOL, (
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)),
        "ShowWindow": (wintypes.BOOL, (wintypes.HWND, ctypes.c_int)),
        "ReleaseCapture": (wintypes.BOOL, ()),
        "SendMessageW": (ctypes.c_ssize_t, (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
        "MonitorFromPoint": (wintypes.HANDLE, (wintypes.POINT, wintypes.DWORD)),
        "GetMonitorInfoW": (wintypes.BOOL, (wintypes.HANDLE, ctypes.POINTER(MONITORINFO))),
    },
    kernel32: {
        "GetCurrentThreadId": (wintypes.DWORD, ()),
        "OpenProcess": (wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)),
        "QueryFullProcessImageNameW": (
            wintypes.BOOL, (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))),
        "CloseHandle": (wintypes.BOOL, (wintypes.HANDLE,)),
    },
    shell32: {
        "IsUserAnAdmin": (wintypes.BOOL, ()),
        "ShellExecuteW": (wintypes.HINSTANCE, (
            wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int)),
    },
}
for _dll, _functions in _PROTOTYPES.items():
    for _name, (_restype, _argtypes) in _functions.items():
        _function = getattr(_dll, _name)
        _function.restype, _function.argtypes = _restype, _argtypes

# 32-bit Windows only has the non-"Ptr" versions.
_get_window_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
_set_window_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
_get_window_long.restype, _get_window_long.argtypes = ctypes.c_ssize_t, (wintypes.HWND, ctypes.c_int)
_set_window_long.restype, _set_window_long.argtypes = ctypes.c_ssize_t, (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)


# --- process ------------------------------------------------------------------

def is_admin():
    return bool(shell32.IsUserAnAdmin())


def relaunch_as_admin(executable, *args):
    params = subprocess.list2cmdline(args) or None
    result = shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
    return (result or 0) > 32


def message_box(text, title):
    user32.MessageBoxW(None, text, title, MB_ICONWARNING)


def set_process_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def use_physical_pixels():
    """Real screen coordinates on this thread, even with monitors at different scales."""
    return bool(user32.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))


def _dwm_set(hwnd, values):
    """Sets DWM window attributes; silently does nothing before Windows 11."""
    try:
        dwm = ctypes.WinDLL("dwmapi")
        for attribute, value in values:
            value = wintypes.DWORD(value)
            dwm.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), wintypes.DWORD(attribute), ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def colorref(color):
    """#rrggbb as the 0x00bbggrr value Windows expects."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return r | g << 8 | b << 16


def style_borderless_window(hwnd, border):
    """Gives a window without a title bar a taskbar button, minimizing and Windows 11's rounded corners."""
    extended = _get_window_long(hwnd, GWL_EXSTYLE)
    _set_window_long(hwnd, GWL_EXSTYLE, (extended & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
    _set_window_long(hwnd, GWL_STYLE, _get_window_long(hwnd, GWL_STYLE) | WS_MINIMIZEBOX | WS_SYSMENU)
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    _dwm_set(hwnd, [(DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND), (DWMWA_BORDER_COLOR, colorref(border))])


def window_styles(hwnd):
    return _get_window_long(hwnd, GWL_STYLE) & 0xFFFFFFFF, _get_window_long(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF


def minimize_window(hwnd):
    user32.ShowWindow(hwnd, SW_MINIMIZE)


def begin_window_drag(hwnd):
    """Lets Windows move the window with the mouse, as if its title bar were being dragged."""
    user32.ReleaseCapture()
    user32.SendMessageW(hwnd, WM_NCLBUTTONDOWN, HTCAPTION, 0)


def work_area_at_cursor():
    """The usable area (without the taskbar) of the monitor under the mouse."""
    cursor = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(cursor))
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromPoint(cursor, MONITOR_DEFAULTTONEAREST), ctypes.byref(info))
    return rect_tuple(info.rcWork)


# --- windows ------------------------------------------------------------------

def _process_name(pid):
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _read_text(getter, hwnd):
    buf = ctypes.create_unicode_buffer(256)
    getter(hwnd, buf, len(buf))
    return buf.value


def rect_tuple(rect):
    return (rect.left, rect.top, rect.right, rect.bottom)


def describe_window(hwnd):
    if not hwnd:
        return "none"
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    title = _read_text(user32.GetWindowTextW, hwnd)
    return f"'{title}' ({_read_text(user32.GetClassNameW, hwnd)}) at {rect_tuple(rect)}"


def client_size(hwnd):
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    return rect.right, rect.bottom


def find_game_window():
    found = []

    @WNDENUMPROC
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        if _read_text(user32.GetClassNameW, hwnd) != GAME_WINDOW_CLASS:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if _read_text(user32.GetWindowTextW, hwnd) in GAME_TITLES or _process_name(pid.value) in GAME_EXES:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def foreground_window():
    return user32.GetForegroundWindow()


# --- input --------------------------------------------------------------------

def send_global(vk, up):
    """Simulates a real key press; whichever window has focus receives it."""
    key = INPUT(type=INPUT_KEYBOARD)
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    key.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=KEYEVENTF_KEYUP if up else 0)
    return user32.SendInput(1, ctypes.byref(key), ctypes.sizeof(INPUT)) == 1


def post_key(hwnd, vk, up):
    """Delivers a key straight to one window, bypassing whatever has focus."""
    lparam = 1 | (user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) << 16)
    if up:
        lparam |= 0xC0000000
    return bool(user32.PostMessageW(hwnd, WM_KEYUP if up else WM_KEYDOWN, vk, lparam))


def post_click(hwnd, up):
    """Left-clicks the center of a window without moving the real mouse."""
    width, height = client_size(hwnd)
    lparam = ((height // 2) << 16) | (width // 2)
    if up:
        return bool(user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam))
    return bool(user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam))


def fake_focus(hwnd, focused):
    """Tells only that window it gained (or lost) focus. Real focus does not change."""
    if focused:
        messages = [(WM_ACTIVATEAPP, 1), (WM_ACTIVATE, WA_ACTIVE), (WM_SETFOCUS, 0)]
    else:
        messages = [(WM_KILLFOCUS, 0), (WM_ACTIVATE, WA_INACTIVE), (WM_ACTIVATEAPP, 0)]
    for message, wparam in messages:
        user32.PostMessageW(hwnd, message, wparam, 0)


# --- mouse --------------------------------------------------------------------

def virtual_screen():
    x, y = user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    return (x, y, x + user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), y + user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


def cursor_clip_rect():
    """The area the mouse is confined to, or None when it can roam every screen."""
    clip = wintypes.RECT()
    user32.GetClipCursor(ctypes.byref(clip))
    left, top, right, bottom = virtual_screen()
    screens = (right - left) * (bottom - top)
    if (clip.right - clip.left) * (clip.bottom - clip.top) < screens * 0.9:
        return rect_tuple(clip)
    return None


def release_cursor():
    user32.ClipCursor(None)


def cursor_and_center(hwnd):
    width, height = client_size(hwnd)
    center = wintypes.POINT(width // 2, height // 2)
    user32.ClientToScreen(hwnd, ctypes.byref(center))
    cursor = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(cursor))
    return (cursor.x, cursor.y), (center.x, center.y)


# --- keyboard names -------------------------------------------------------------

def pressed_modifiers():
    def down(vk):
        return user32.GetKeyState(vk) & 0x8000

    mods = 0
    if down(VK_CONTROL):
        mods |= MOD_CONTROL
    if down(VK_MENU):
        mods |= MOD_ALT
    if down(VK_SHIFT):
        mods |= MOD_SHIFT
    if down(VK_LWIN) or down(VK_RWIN):
        mods |= MOD_WIN
    return mods


def key_name(vk):
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    if vk in NAMED_KEYS:
        return NAMED_KEYS[vk]
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC_EX)
    if scan:
        lparam = ((scan & 0xFF) << 16) | ((1 << 24) if scan & 0xFF00 else 0)
        buf = ctypes.create_unicode_buffer(64)
        if user32.GetKeyNameTextW(lparam, buf, len(buf)):
            return buf.value
    return f"Key {vk}"


def hotkey_label(vk, mods):
    names = [(MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win")]
    return " + ".join([name for flag, name in names if mods & flag] + [key_name(vk)])
