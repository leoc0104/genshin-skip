"""Genshin Skip: fica clicando/apertando F para pular diálogos do Genshin.

Modo padrão (segundo plano): manda clique + F direto para a janela do Genshin e,
quando você sai dele, "finge" pro jogo que ele continua em foco, porque o Genshin
ignora comandos quando sabe que está em segundo plano.

Trava de segurança: se o jogo, achando que está em foco, prender o mouse, o script
solta na hora; se o jogo insistir (ou ficar puxando o mouse pro centro), o script
desfaz o truque e para sozinho.

Tudo que acontece vai pro arquivo genshin_skip.log, ao lado deste script.

Abra com duplo clique. Precisa de administrador porque o Genshin roda como
administrador, e o Windows bloqueia mensagens vindas de um programa comum.
F8 liga/desliga de qualquer lugar.
"""

import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from ctypes import wintypes
from tkinter import ttk

GAME_EXES = {"genshinimpact.exe", "yuanshen.exe"}
GAME_TITLES = {"Genshin Impact", "原神"}
GAME_WINDOW_CLASS = "UnityWndClass"

TOGGLE_HOTKEY_VK = 0x77
TOGGLE_HOTKEY_NAME = "F8"
HOLD_SECONDS = 0.04
DEFAULT_INTERVAL_MS = 80
MIN_INTERVAL_MS, MAX_INTERVAL_MS = 20, 2000
# A trava só desliga o script se o jogo insistir: N eventos dentro de uma janela de tempo.
CLIP_EVENTS_TO_STOP, CLIP_WINDOW_SECONDS = 3, 3.0
CENTER_PULLS_TO_STOP, CENTER_WINDOW_SECONDS = 2, 2.0
LOG_EVERY_N_PRESSES = 25
LOG_PATH = os.path.splitext(os.path.abspath(__file__))[0] + ".log"

VK_F, VK_SPACE = 0x46, 0x20
# nome -> (clicar?, tecla). O clique sempre vai direto pra janela do Genshin, no centro dela.
ACTIONS = {
    "Clique + F": (True, VK_F),
    "Clique": (True, None),
    "F": (False, VK_F),
    "Espaço": (False, VK_SPACE),
}
DEFAULT_ACTION = "Clique + F"

MODE_BACKGROUND, MODE_FOCUS = "background", "focus"
MODES = [
    (MODE_BACKGROUND, "Segundo plano: finge pro Genshin que ele está em foco (experimental)"),
    (MODE_FOCUS, "Só com o Genshin em foco (funciona com certeza, mas o jogo precisa estar na frente)"),
]
DEFAULT_MODE = MODE_BACKGROUND

# --- Log ---------------------------------------------------------------------

_log_lock = threading.Lock()
_log_start = time.monotonic()


def log(message, fresh=False):
    line = f"[{time.monotonic() - _log_start:8.2f}s] {message}\n"
    with _log_lock:
        try:
            with open(LOG_PATH, "w" if fresh else "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass


# --- Win32 -------------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0
WM_ACTIVATE, WM_SETFOCUS, WM_KILLFOCUS, WM_ACTIVATEAPP = 0x0006, 0x0007, 0x0008, 0x001C
WA_INACTIVE, WA_ACTIVE = 0, 1
WM_KEYDOWN, WM_KEYUP, WM_HOTKEY = 0x0100, 0x0101, 0x0312
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
MK_LBUTTON = 0x0001
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 1
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MB_ICONWARNING = 0x30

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


class _InputUnion(ctypes.Union):
    # MOUSEINPUT is the largest member, so it makes sizeof(INPUT) match Windows.
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
LPRECT, LPPOINT = ctypes.POINTER(wintypes.RECT), ctypes.POINTER(wintypes.POINT)

user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.PostMessageW.restype = wintypes.BOOL
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClientRect.argtypes = (wintypes.HWND, LPRECT)
user32.GetClientRect.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = (wintypes.HWND, LPRECT)
user32.GetWindowRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = (wintypes.HWND, LPPOINT)
user32.ClientToScreen.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (LPPOINT,)
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetClipCursor.argtypes = (LPRECT,)
user32.GetClipCursor.restype = wintypes.BOOL
user32.ClipCursor.argtypes = (LPRECT,)
user32.ClipCursor.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_ssize_t,)
user32.SetThreadDpiAwarenessContext.restype = ctypes.c_ssize_t
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.GetMessageW.restype = wintypes.BOOL
user32.MessageBoxW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)
user32.MessageBoxW.restype = ctypes.c_int
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL
shell32.IsUserAnAdmin.argtypes = ()
shell32.IsUserAnAdmin.restype = wintypes.BOOL
shell32.ShellExecuteW.argtypes = (
    wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int)
shell32.ShellExecuteW.restype = wintypes.HINSTANCE


def is_admin():
    return bool(shell32.IsUserAnAdmin())


def relaunch_as_admin():
    args = [os.path.abspath(sys.argv[0]), *sys.argv[1:]]
    params = " ".join(f'"{a}"' for a in args)
    result = shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    return (result or 0) > 32


def use_physical_pixels():
    """Coordenadas reais de tela nesta thread, mesmo com monitores de escalas diferentes."""
    return bool(user32.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))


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


def _rect_tuple(rect):
    return (rect.left, rect.top, rect.right, rect.bottom)


def describe_window(hwnd):
    if not hwnd:
        return "nenhuma"
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return f"'{_read_text(user32.GetWindowTextW, hwnd)}' ({_read_text(user32.GetClassNameW, hwnd)}) em {_rect_tuple(rect)}"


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


def send_global(vk, up):
    """Simula a tecla de verdade; quem recebe é a janela em foco."""
    key = INPUT(type=INPUT_KEYBOARD)
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    key.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=KEYEVENTF_KEYUP if up else 0)
    return user32.SendInput(1, ctypes.byref(key), ctypes.sizeof(INPUT)) == 1


def post_key(hwnd, vk, up):
    """Entrega a tecla só para a janela do Genshin, sem passar pela janela em foco."""
    lparam = 1 | (user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) << 16)
    if up:
        lparam |= 0xC0000000
    return bool(user32.PostMessageW(hwnd, WM_KEYUP if up else WM_KEYDOWN, vk, lparam))


def post_click(hwnd, up):
    """Clica no centro da janela do Genshin sem mover o seu mouse."""
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    lparam = ((rect.bottom // 2) << 16) | (rect.right // 2)
    if up:
        return bool(user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lparam))
    return bool(user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam))


def fake_focus(hwnd, focused):
    """Diz só pra janela do Genshin que ela ganhou (ou perdeu) o foco. O foco real não muda."""
    if focused:
        messages = [(WM_ACTIVATEAPP, 1), (WM_ACTIVATE, WA_ACTIVE), (WM_SETFOCUS, 0)]
    else:
        messages = [(WM_KILLFOCUS, 0), (WM_ACTIVATE, WA_INACTIVE), (WM_ACTIVATEAPP, 0)]
    for message, wparam in messages:
        user32.PostMessageW(hwnd, message, wparam, 0)


def virtual_screen():
    x, y = user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    return (x, y, x + user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), y + user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


def cursor_clipped():
    """Retorna a área onde o mouse está preso, ou None se ele está livre em todas as telas."""
    clip = wintypes.RECT()
    user32.GetClipCursor(ctypes.byref(clip))
    left, top, right, bottom = virtual_screen()
    screens = (right - left) * (bottom - top)
    if (clip.right - clip.left) * (clip.bottom - clip.top) < screens * 0.9:
        return _rect_tuple(clip)
    return None


def cursor_and_center(hwnd):
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    center = wintypes.POINT(rect.right // 2, rect.bottom // 2)
    user32.ClientToScreen(hwnd, ctypes.byref(center))
    cursor = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(cursor))
    return (cursor.x, cursor.y), (center.x, center.y)


def cursor_at_center(hwnd):
    (cx, cy), (gx, gy) = cursor_and_center(hwnd)
    return abs(cx - gx) <= 1 and abs(cy - gy) <= 1


def tap(send):
    if not send(False):
        return False
    time.sleep(HOLD_SECONDS)
    send(True)
    return True


def _recent(events, now, window):
    while events and now - events[0] > window:
        events.popleft()
    return len(events)


# --- Repetidor ---------------------------------------------------------------

class Spammer:
    def __init__(self):
        self.active = threading.Event()
        self.mode = DEFAULT_MODE
        self.action = ACTIONS[DEFAULT_ACTION]
        self.interval = DEFAULT_INTERVAL_MS / 1000
        self.presses = 0
        self.state = ""
        self.stop_note = ""
        self.game_hwnd = None
        self._last_lookup = 0.0
        self._reset_session()
        threading.Thread(target=self._run, daemon=True).start()

    def _reset_session(self):
        self._was_in_front = None
        self._faked = False
        self._was_at_center = True  # cursor parado no centro (comum no diálogo) não conta como puxão
        self._clip_events = deque()
        self._center_pulls = deque()

    def _refresh_game_window(self):
        hwnd = self.game_hwnd
        stale = time.monotonic() - self._last_lookup > 1.5
        if stale or not hwnd or not user32.IsWindow(hwnd):
            self.game_hwnd = find_game_window()
            self._last_lookup = time.monotonic()
            if self.game_hwnd != hwnd:
                if self.game_hwnd:
                    client = wintypes.RECT()
                    user32.GetClientRect(self.game_hwnd, ctypes.byref(client))
                    log(f"Genshin encontrado: {describe_window(self.game_hwnd)}, área interna {client.right}x{client.bottom}")
                else:
                    log("Genshin não encontrado")
        return self.game_hwnd

    def _run(self):
        use_physical_pixels()
        was_active = False
        while True:
            hwnd = self._refresh_game_window()
            if not self.active.is_set():
                if was_active:
                    log(f"Parado ({self.presses} envios no total)")
                    self.release_game(hwnd)
                    was_active = False
                self.active.wait(1.0)
                continue
            if not was_active:
                was_active, self.stop_note = True, ""
                self._reset_session()
                name = next(n for n, a in ACTIONS.items() if a == self.action)
                log(f"Iniciado: modo={self.mode}, envio={name}, intervalo={int(self.interval * 1000)}ms, "
                    f"telas={virtual_screen()}, na frente: {describe_window(user32.GetForegroundWindow())}")
            self.state = self._press_once(hwnd)
            time.sleep(self.interval)

    def release_game(self, hwnd=None):
        """Desfaz o foco falso, pro Genshin não achar que continua na frente."""
        hwnd = hwnd or self.game_hwnd
        if hwnd and self._faked and user32.GetForegroundWindow() != hwnd:
            fake_focus(hwnd, False)
            log("Foco falso desfeito")
        self._faked = False

    def _mouse_guard(self, hwnd):
        """Solta o mouse se o jogo prender; devolve o motivo pra parar se ele insistir."""
        now = time.monotonic()
        clip = cursor_clipped()
        if clip:
            user32.ClipCursor(None)
            self._clip_events.append(now)
            log(f"O jogo prendeu o mouse em {clip} (telas {virtual_screen()}); soltei")
        cursor, center = cursor_and_center(hwnd)
        at_center = abs(cursor[0] - center[0]) <= 1 and abs(cursor[1] - center[1]) <= 1
        if at_center and not self._was_at_center:
            self._center_pulls.append(now)
            log(f"Mouse voltou pro centro do Genshin {center}")
        self._was_at_center = at_center
        if _recent(self._clip_events, now, CLIP_WINDOW_SECONDS) >= CLIP_EVENTS_TO_STOP:
            return "o jogo ficou prendendo o mouse na janela dele"
        if _recent(self._center_pulls, now, CENTER_WINDOW_SECONDS) >= CENTER_PULLS_TO_STOP:
            return "o jogo ficou puxando o mouse pro centro"
        return None

    def _auto_stop(self, hwnd, reason):
        self.active.clear()
        self.release_game(hwnd)
        user32.ClipCursor(None)
        self.stop_note = f"Parou sozinho: {reason}."
        log(f"PAROU SOZINHO: {reason}")
        return "Parado"

    def _press_once(self, hwnd):
        mode, (click, vk) = self.mode, self.action
        if not hwnd:
            return "Esperando o Genshin abrir..."
        foreground = user32.GetForegroundWindow()
        in_front = foreground == hwnd
        if in_front != self._was_in_front:
            log("Genshin está na frente" if in_front else f"Genshin foi pro fundo; na frente: {describe_window(foreground)}")
            self._was_in_front = in_front
        if mode == MODE_FOCUS:
            if not in_front:
                return "Pausado: Genshin fora de foco"
            send_key = lambda up: send_global(vk, up)
        else:
            if in_front:
                self._faked = False
            else:
                reason = self._mouse_guard(hwnd)
                if reason:
                    return self._auto_stop(hwnd, reason)
                if not self._faked:
                    fake_focus(hwnd, True)
                    self._faked = True
                    log("Foco falso enviado pro Genshin")
            send_key = lambda up: post_key(hwnd, vk, up)
        ok = True
        if click:
            ok = tap(lambda up: post_click(hwnd, up)) and ok
        if vk is not None:
            ok = tap(send_key) and ok
        if not ok:
            log(f"Erro ao enviar (código {ctypes.get_last_error()})")
            return "Erro ao enviar (abriu como administrador?)"
        self.presses += 1
        if self.presses % LOG_EVERY_N_PRESSES == 0:
            log(f"{self.presses} envios (Genshin {'na frente' if in_front else 'no fundo'})")
        return "Enviando pro Genshin..."


def listen_toggle_hotkey(events):
    if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_NOREPEAT, TOGGLE_HOTKEY_VK):
        log("F8 ocupado por outro programa")
        events.put("hotkey_failed")
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            events.put("toggle")


# --- Interface ---------------------------------------------------------------

class App:
    def __init__(self, root, spammer):
        self.root = root
        self.spammer = spammer
        self.events = queue.Queue()
        self.hotkey_ok = True

        root.title("Genshin Skip")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        frame = ttk.Frame(root, padding=16)
        frame.grid()

        self.status_var = tk.StringVar()
        self.note_var = tk.StringVar()
        self.game_var = tk.StringVar()
        self.count_var = tk.StringVar()
        self.mode_var = tk.StringVar(value=DEFAULT_MODE)
        self.action_var = tk.StringVar(value=DEFAULT_ACTION)
        self.interval_var = tk.StringVar(value=str(DEFAULT_INTERVAL_MS))

        ttk.Label(frame, textvariable=self.status_var, font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, textvariable=self.note_var, foreground="#b45309", wraplength=460).grid(
            row=1, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, textvariable=self.game_var).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(0, 12))

        modes = ttk.LabelFrame(frame, text="Modo", padding=8)
        modes.grid(row=3, column=0, columnspan=2, sticky="ew")
        for value, label in MODES:
            ttk.Radiobutton(modes, text=label, value=value, variable=self.mode_var).pack(anchor="w")

        ttk.Label(frame, text="O que enviar").grid(row=4, column=0, sticky="w", pady=(12, 4))
        ttk.Combobox(frame, textvariable=self.action_var, values=list(ACTIONS), state="readonly", width=12).grid(
            row=4, column=1, sticky="w", pady=(12, 4))
        ttk.Label(frame, text="Intervalo (ms)").grid(row=5, column=0, sticky="w", padx=(0, 12))
        ttk.Spinbox(frame, from_=MIN_INTERVAL_MS, to=MAX_INTERVAL_MS, increment=10,
                    textvariable=self.interval_var, width=10).grid(row=5, column=1, sticky="w")

        self.toggle_btn = ttk.Button(frame, command=self.toggle)
        self.toggle_btn.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(16, 8))

        ttk.Label(frame, textvariable=self.count_var, foreground="gray").grid(
            row=7, column=0, columnspan=2, sticky="w")

        threading.Thread(target=listen_toggle_hotkey, args=(self.events,), daemon=True).start()
        self.tick()

    def toggle(self):
        if self.spammer.active.is_set():
            self.spammer.active.clear()
        else:
            self.spammer.active.set()

    def close(self):
        self.spammer.active.clear()
        self.spammer.release_game()
        log("Script fechado")
        self.root.destroy()

    def _sync_settings(self):
        self.spammer.mode = self.mode_var.get()
        self.spammer.action = ACTIONS[self.action_var.get()]
        try:
            ms = int(self.interval_var.get())
        except ValueError:
            return
        self.spammer.interval = min(max(ms, MIN_INTERVAL_MS), MAX_INTERVAL_MS) / 1000

    def tick(self):
        while not self.events.empty():
            event = self.events.get_nowait()
            if event == "toggle":
                self.toggle()
            elif event == "hotkey_failed":
                self.hotkey_ok = False

        self._sync_settings()
        running = self.spammer.active.is_set()
        self.status_var.set(self.spammer.state if running else "Parado")
        self.note_var.set("" if running else self.spammer.stop_note)
        found = self.spammer.game_hwnd is not None
        self.game_var.set("Genshin: encontrado ✔" if found else "Genshin: não encontrado (abra o jogo)")
        self.toggle_btn.configure(text=f"{'Parar' if running else 'Iniciar'} ({TOGGLE_HOTKEY_NAME})")
        hotkey_note = "" if self.hotkey_ok else f"  ·  {TOGGLE_HOTKEY_NAME} ocupado por outro programa"
        self.count_var.set(f"Envios: {self.spammer.presses}{hotkey_note}")
        self.root.after(150, self.tick)


def main():
    if not is_admin():
        if not relaunch_as_admin():
            user32.MessageBoxW(
                None,
                "O Genshin roda como administrador, então este script também precisa.\n"
                "Abra de novo e aceite o pedido do Windows.",
                "Genshin Skip",
                MB_ICONWARNING,
            )
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    log(f"Genshin Skip aberto (admin={is_admin()}, Windows {sys.getwindowsversion().build})", fresh=True)
    root = tk.Tk()
    App(root, Spammer())
    root.mainloop()


if __name__ == "__main__":
    main()
