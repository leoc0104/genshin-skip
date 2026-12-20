"""Genshin-inspired interface: night-blue panels, cream buttons and gold trim.

Everything is drawn on one canvas and redrawn whenever something changes;
clickable areas are registered as regions during each render.
"""

import base64
import os
import queue
import tkinter as tk
import tkinter.font as tkfont

from . import engine, i18n, icon, settings, shapes, winapi

BG = "#151926"
CARD = "#1f2538"
CARD_SOFT = "#1a1f2f"
CARD_HOVER = "#262d44"
LINE = "#333b55"
GOLD = "#d3bc8e"
GOLD_SOFT = "#9c8a66"
CREAM = "#ece5d8"
CREAM_HOVER = "#f8f3ea"
INK = "#3b4255"
MUTED = "#8c92a6"
ANEMO = "#6fd0b4"
AMBER = "#e8b960"
PYRO = "#e57861"

WIDTH = 440
MARGIN = 24
TICK_MS = 120
INTERVAL_STEP_MS = 10


def mix(a, b, t):
    """Blends two #rrggbb colors: t=0 gives a, t=1 gives b."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


def spaced(text):
    """Letter-spaced capitals, like the game's menu headings."""
    return "\u2009".join(text.upper())


def make_icon(root, size=64):
    image = tk.PhotoImage(master=root, width=size, height=size)
    image.put(" ".join("{" + " ".join(row) + "}" for row in icon.pixels(size, BG, GOLD)))
    return image


class App:
    def __init__(self, root, prefs, prefs_path, log_path, spammer=None, listener=None):
        self.root = root
        self.prefs = prefs
        self.prefs_path = prefs_path
        self.log_path = log_path
        self.events = queue.Queue()
        self.spammer = spammer or engine.Spammer()
        self.spammer.configure(mode=prefs["mode"], action=prefs["action"], interval_ms=prefs["interval_ms"])
        self.listener = listener or engine.HotkeyListener(self.events, prefs["hotkey_vk"], prefs["hotkey_mods"])
        self.capturing = False
        self.hotkey_registered = True
        self.hotkey_taken = None  # label of a key that another program already owns
        self.hover = None
        self.regions = []
        self._view = None
        self.frame = None  # the window's Win32 handle, known once it is shown
        self.drag_offset = None  # where the mouse grabbed the window, while dragging it
        self.images = {}  # antialiased shapes already rendered, by size and colors

        self.scale = root.winfo_fpixels("1i") / 96
        self.fonts = {
            "title": tkfont.Font(root, family="Georgia", size=17, weight="bold"),
            "star": tkfont.Font(root, family="Segoe UI Symbol", size=16),
            "button": tkfont.Font(root, family="Segoe UI Semibold", size=13),
            "bold": tkfont.Font(root, family="Segoe UI Semibold", size=10),
            "small": tkfont.Font(root, family="Segoe UI", size=9),
            "section": tkfont.Font(root, family="Segoe UI Semibold", size=8),
            "glyph": tkfont.Font(root, family="Segoe UI Symbol", size=10),
            "tiny": tkfont.Font(root, family="Segoe UI Symbol", size=7),
        }

        root.title("Genshin Skip")
        root.configure(bg=BG)
        root.resizable(False, False)
        root.overrideredirect(True)  # no native title bar: the canvas draws its own window buttons
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.canvas = tk.Canvas(root, width=self.px(WIDTH), height=self.px(640), bg=BG,
                                highlightthickness=0, borderwidth=0)
        self.canvas.pack()
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda _e: self.set_hover(None))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.end_drag)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        root.bind("<KeyPress>", self.on_key)
        self.icon = make_icon(root)
        root.iconphoto(True, self.icon)

        self.render()
        self.tick()

    def show(self):
        """Shows the window centered on the monitor under the mouse, with a taskbar button."""
        root = self.root
        root.update_idletasks()
        left, top, right, bottom = winapi.work_area_at_cursor()
        x = left + (right - left - root.winfo_reqwidth()) // 2
        y = top + (bottom - top - root.winfo_reqheight()) // 2
        root.geometry(f"+{x}+{y}")
        root.attributes("-alpha", 0.0)  # restyling happens while mapped; keep it invisible meanwhile
        root.deiconify()
        root.update_idletasks()
        self.frame = int(root.wm_frame(), 16)
        winapi.style_borderless_window(self.frame, border=GOLD_SOFT)
        root.withdraw()  # mapping it again makes the taskbar pick up the new style
        root.deiconify()
        root.attributes("-alpha", 1.0)
        root.focus_force()

    # --- drawing primitives ---------------------------------------------------

    def px(self, value):
        return int(round(value * self.scale))

    def t(self, name, /, **kwargs):
        return i18n.t(self.prefs["language"], name, **kwargs)

    def measure(self, text, font):
        return self.fonts[font].measure(text) / self.scale

    def shape(self, key, render):
        """A cached PhotoImage of an antialiased shape (Tk's own canvas shapes have jagged edges)."""
        image = self.images.get(key)
        if image is None:
            data = base64.b64encode(render()).decode("ascii")
            image = self.images[key] = tk.PhotoImage(master=self.root, data=data, format="png")
        return image

    def line_width(self):
        return max(1.0, self.scale)  # outlines are 1 px at 100% and grow with the display scale

    def rect(self, x1, y1, x2, y2, radius, fill, outline=None):
        left, top = self.px(x1), self.px(y1)
        width, height = self.px(x2) - left, self.px(y2) - top
        radius, line = radius * self.scale, self.line_width()
        image = self.shape(("rect", width, height, radius, fill, outline, line),
                           lambda: shapes.rounded_rect(width, height, radius, fill, outline, line))
        self.canvas.create_image(left, top, image=image, anchor="nw")

    def text(self, x, y, text, font, fill, anchor="nw", width=None, justify="left"):
        extra = {"width": self.px(width)} if width else {}
        self.canvas.create_text(self.px(x), self.px(y), text=text, font=self.fonts[font], fill=fill,
                                anchor=anchor, justify=justify, **extra)

    def line(self, x1, y1, x2, y2, fill):
        """Straight horizontal or vertical lines only: Tk draws slanted ones jagged (use shapes instead)."""
        self.canvas.create_line(self.px(x1), self.px(y1), self.px(x2), self.px(y2), fill=fill,
                                width=max(1, round(self.scale)))

    def circle(self, cx, cy, radius, fill, outline=None):
        self.rect(cx - radius, cy - radius, cx + radius, cy + radius, radius, fill, outline)

    def region(self, x1, y1, x2, y2, key, on_click=None, on_wheel=None):
        self.regions.append((x1, y1, x2, y2, key, on_click, on_wheel))

    def glyph_line(self, y, glyph, glyph_color, label, label_color, font):
        """A centered status line: colored glyph + text."""
        glyph_w, label_w = self.measure(glyph, "glyph"), self.measure(label, font)
        x = WIDTH / 2 - (glyph_w + 7 + label_w) / 2
        self.text(x, y, glyph, "glyph", glyph_color, anchor="w")
        self.text(x + glyph_w + 7, y, label, font, label_color, anchor="w")

    # --- layout ---------------------------------------------------------------

    def render(self):
        self.canvas.delete("all")
        self.regions = []
        y = self.draw_header(20)
        y = self.draw_divider(y + 10)
        y = self.draw_hero(y + 18)
        y = self.draw_section(y + 22, self.t("section_mode"))
        y = self.draw_modes(y + 10)
        y = self.draw_section(y + 20, self.t("section_send"))
        y = self.draw_actions(y + 10)
        y = self.draw_controls(y + 20)
        y = self.draw_footer(y + 8)
        self.canvas.configure(height=self.px(y + 18))

    def draw_header(self, y):
        self.text(MARGIN - 2, y + 15, "✦", "star", GOLD, anchor="w")
        self.text(MARGIN + 26, y, "Genshin Skip", "title", CREAM)
        self.text(MARGIN + 27, y + 30, self.t("subtitle"), "small", MUTED)
        buttons_left = self.draw_window_buttons(WIDTH - MARGIN, y + 18)
        self.line(buttons_left - 11, y + 10, buttons_left - 11, y + 26, LINE)
        self.draw_language_switch(buttons_left - 22, y + 6)
        return y + 50

    def draw_window_buttons(self, right, cy):
        """Round minimize and close buttons in place of the native title bar's; returns their left edge."""
        radius, gap = 12, 6
        close_x, minimize_x = right - radius, right - 3 * radius - gap
        for key, cx, action in (("minimize", minimize_x, self.minimize), ("close", close_x, self.close)):
            hover = self.hover == key
            if hover and key == "close":
                fill, outline, glyph = PYRO, PYRO, CREAM
            elif hover:
                fill, outline, glyph = CREAM, GOLD, INK
            else:
                fill, outline, glyph = BG, mix(GOLD, BG, 0.45), GOLD
            size, scale, line = self.px(2 * radius), self.scale, self.line_width()
            image = self.shape(("button", key, size, fill, outline, glyph, line),
                               lambda k=key, f=fill, o=outline, g=glyph: shapes.round_button(
                                   size, f, o, g, k, line=line, glyph_width=1.6 * scale, arm=4.2 * scale))
            self.canvas.create_image(self.px(cx), self.px(cy), image=image, anchor="center")
            self.region(cx - radius, cy - radius, cx + radius, cy + radius, key, action)
        return minimize_x - radius

    def draw_language_switch(self, right, y):
        width, height, gap = 36, 24, 4
        x = right - len(i18n.LANGUAGES) * width - gap
        for code in i18n.LANGUAGES:
            key = f"lang:{code}"
            selected, hover = self.prefs["language"] == code, self.hover == key
            fill = GOLD if selected else (CARD_HOVER if hover else BG)
            outline = GOLD if selected else (GOLD_SOFT if hover else LINE)
            self.rect(x, y, x + width, y + height, 8, fill, outline)
            color = INK if selected else (CREAM if hover else MUTED)
            self.text(x + width / 2, y + height / 2, code.upper(), "section", color, anchor="center")
            if not selected:
                self.region(x, y, x + width, y + height, key, lambda c=code: self.set_language(c))
            x += width + gap

    def draw_divider(self, y):
        mid, color = WIDTH / 2, mix(GOLD, BG, 0.55)
        self.line(MARGIN, y, mid - 16, y, color)
        self.line(mid + 16, y, WIDTH - MARGIN, y, color)
        self.text(mid, y, "◆", "glyph", GOLD, anchor="center")
        self.text(mid - 24, y, "◆", "tiny", GOLD_SOFT, anchor="center")
        self.text(mid + 24, y, "◆", "tiny", GOLD_SOFT, anchor="center")
        return y

    def draw_hero(self, y):
        height = 172
        self.rect(MARGIN, y, WIDTH - MARGIN, y + height, 14, CARD, mix(GOLD, CARD, 0.5))
        running = self.spammer.active.is_set()

        bw, bh = 248, 52
        bx, by = (WIDTH - bw) / 2, y + 24
        cy = by + bh / 2
        hover = self.hover == "main"
        self.rect(bx, by, bx + bw, by + bh, bh / 2, CREAM_HOVER if hover else CREAM, GOLD if hover else CREAM)
        self.circle(bx + 27, cy, 17, INK)
        self.text(bx + 27 + (0 if running else 1), cy, "■" if running else "▶", "glyph", GOLD, anchor="center")
        key_label = winapi.hotkey_label(self.prefs["hotkey_vk"], self.prefs["hotkey_mods"])
        key_width = self.measure(key_label, "small") if self.hotkey_registered else 0
        if key_width:
            self.text(bx + bw - 20, cy, key_label, "small", mix(INK, CREAM, 0.42), anchor="e")
        label_center = (bx + 50 + bx + bw - 20 - key_width - 6) / 2
        self.text(label_center, cy, self.t("stop" if running else "start"), "button", INK, anchor="center")
        self.region(bx, by, bx + bw, by + bh, "main", self.toggle)

        status_y = by + bh + 22
        label, color = self.status_line(running)
        self.glyph_line(status_y, "●", color, label, CREAM, "bold")
        found = self.spammer.game_hwnd is not None
        self.glyph_line(status_y + 23, "✓" if found else "✕", ANEMO if found else PYRO,
                        self.t("game_found" if found else "game_missing"), MUTED, "small")
        if not running and self.spammer.stop_reason:
            self.text(WIDTH / 2, status_y + 40, self.t(f"stopped_{self.spammer.stop_reason}"), "small", AMBER,
                      anchor="n", width=WIDTH - 2 * MARGIN - 40, justify="center")
        return y + height

    def status_line(self, running):
        if not running:
            return self.t("status_stopped"), MUTED
        status = self.spammer.status
        if status == "waiting":
            return self.t("status_waiting"), AMBER
        if status == "paused":
            return self.t("status_paused"), AMBER
        if status == "error":
            return self.t("status_error"), PYRO
        return self.t("status_sending"), ANEMO

    def draw_section(self, y, title, x=MARGIN, right=WIDTH - MARGIN):
        label = spaced(title)
        self.text(x, y, label, "section", GOLD, anchor="w")
        self.line(x + self.measure(label, "section") + 10, y, right, y, mix(GOLD, BG, 0.78))
        return y

    def draw_modes(self, y):
        height, gap = 56, 8
        for mode in engine.MODES:
            key = f"mode:{mode}"
            selected, hover = self.spammer.mode == mode, self.hover == key
            fill = CARD if selected else (CARD_HOVER if hover else CARD_SOFT)
            outline = GOLD if selected else (GOLD_SOFT if hover else LINE)
            self.rect(MARGIN, y, WIDTH - MARGIN, y + height, 12, fill, outline)
            self.text(MARGIN + 22, y + height / 2, "◆" if selected else "◇", "glyph",
                      GOLD if selected else MUTED, anchor="center")
            self.text(MARGIN + 42, y + 10, self.t(f"mode_{mode}"), "bold", CREAM)
            self.text(MARGIN + 42, y + 31, self.t(f"mode_{mode}_desc"), "small", MUTED)
            if not selected:
                self.region(MARGIN, y, WIDTH - MARGIN, y + height, key, lambda m=mode: self.set_mode(m))
            y += height + gap
        return y - gap

    def draw_actions(self, y):
        actions, gap, height = list(engine.ACTIONS), 6, 36
        width = (WIDTH - 2 * MARGIN - gap * (len(actions) - 1)) / len(actions)
        x = MARGIN
        for action in actions:
            key = f"action:{action}"
            selected, hover = self.spammer.action == action, self.hover == key
            fill = CREAM if selected else (CARD_HOVER if hover else CARD_SOFT)
            outline = CREAM if selected else (GOLD_SOFT if hover else LINE)
            self.rect(x, y, x + width, y + height, 10, fill, outline)
            self.text(x + width / 2, y + height / 2, self.t(f"action_{action}"), "bold",
                      INK if selected else CREAM, anchor="center")
            if not selected:
                self.region(x, y, x + width, y + height, key, lambda a=action: self.set_action(a))
            x += width + gap
        return y + height

    def draw_controls(self, y):
        column_gap, height = 16, 36
        column = (WIDTH - 2 * MARGIN - column_gap) / 2
        left, right = MARGIN, MARGIN + column + column_gap
        self.draw_section(y, self.t("section_interval"), x=left, right=left + column)
        self.draw_section(y, self.t("section_hotkey"), x=right, right=right + column)
        y += 12

        # interval stepper (also reacts to the mouse wheel)
        self.region(left, y, left + column, y + height, "interval", None, self.change_interval)
        self.rect(left + height + 6, y, left + column - height - 6, y + height, 10, CARD_SOFT, LINE)
        self.text(left + column / 2, y + height / 2, self.t("interval_value", ms=self.spammer.interval_ms),
                  "bold", CREAM, anchor="center")
        for x, symbol, step in ((left, "−", -1), (left + column - height, "+", 1)):
            key = f"interval:{step}"
            hover = self.hover == key
            self.rect(x, y, x + height, y + height, 10, CARD_HOVER if hover else CARD_SOFT,
                      GOLD_SOFT if hover else LINE)
            self.text(x + height / 2, y + height / 2 - 1, symbol, "button", GOLD if hover else CREAM,
                      anchor="center")
            self.region(x, y, x + height, y + height, key, lambda s=step: self.change_interval(s))

        # hotkey chip: click, then press the new key
        hover = self.hover == "hotkey"
        label = winapi.hotkey_label(self.prefs["hotkey_vk"], self.prefs["hotkey_mods"])
        if self.capturing:
            outline, text, color = AMBER, self.t("hotkey_capture"), AMBER
        elif not self.hotkey_registered:
            outline, text, color = PYRO, label, PYRO
        else:
            outline, text, color = (GOLD if hover else GOLD_SOFT), label, CREAM
        fill = CARD_HOVER if hover or self.capturing else CARD_SOFT
        self.rect(right, y, right + column, y + height, 10, fill, outline)
        self.text(right + column / 2 - 8, y + height / 2, text, "bold", color, anchor="center")
        if not self.capturing:
            self.text(right + column - 16, y + height / 2, "✎", "glyph", GOLD if hover else MUTED, anchor="center")
        self.region(right, y, right + column, y + height, "hotkey",
                    self.cancel_capture if self.capturing else self.start_capture)

        y += height + 12
        if self.capturing:
            self.text(MARGIN, y, self.t("hotkey_capture_hint"), "small", MUTED, anchor="w")
        elif self.hotkey_taken:
            self.text(MARGIN, y, self.t("hotkey_taken", key=self.hotkey_taken), "small", AMBER, anchor="w")
        return y + 10

    def draw_footer(self, y):
        self.line(MARGIN, y, WIDTH - MARGIN, y, LINE)
        y += 16
        self.text(MARGIN, y, self.t("sent_count", n=self.spammer.presses), "small", MUTED, anchor="w")
        label, hover = self.t("open_log"), self.hover == "log"
        width = self.measure(label, "small")
        self.text(WIDTH - MARGIN, y, label, "small", GOLD if hover else GOLD_SOFT, anchor="e")
        if hover:
            self.line(WIDTH - MARGIN - width, y + 9, WIDTH - MARGIN, y + 9, GOLD)
        self.region(WIDTH - MARGIN - width, y - 10, WIDTH - MARGIN, y + 10, "log", self.open_log)
        return y

    # --- input ----------------------------------------------------------------

    def find_region(self, event, wants_wheel=False):
        x, y = event.x / self.scale, event.y / self.scale
        for x1, y1, x2, y2, key, on_click, on_wheel in reversed(self.regions):
            handler = on_wheel if wants_wheel else on_click
            if handler and x1 <= x <= x2 and y1 <= y <= y2:
                return key, handler
        return None, None

    def on_motion(self, event):
        self.set_hover(self.find_region(event)[0])

    def set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.canvas.configure(cursor="hand2" if key else "")
            self.render()

    def on_click(self, event):
        handler = self.find_region(event)[1]
        if handler:
            handler()
        else:  # empty space works as the title bar
            self.drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def on_drag(self, event):
        # Moved by Tk itself. Handing the drag to Windows' move loop from here would let Tk call back
        # into Python while this callback waits on that loop, which kills the process.
        if self.drag_offset:
            dx, dy = self.drag_offset
            self.root.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def end_drag(self, _event):
        self.drag_offset = None

    def on_wheel(self, event):
        handler = self.find_region(event, wants_wheel=True)[1]
        if handler:
            handler(1 if event.delta > 0 else -1)

    def on_key(self, event):
        if not self.capturing:
            return None
        vk = event.keycode
        if vk == winapi.VK_ESCAPE:
            self.cancel_capture()
        elif vk not in winapi.MODIFIER_VKS:
            self.capturing = False
            self.listener.set(vk, winapi.pressed_modifiers())
            self.render()
        return "break"

    # --- actions --------------------------------------------------------------

    def toggle(self):
        if self.spammer.active.is_set():
            self.spammer.stop()
        else:
            self.spammer.start()
        self.render()

    def save(self, **changes):
        self.prefs.update(changes)
        settings.save(self.prefs_path, self.prefs)
        self.render()

    def set_language(self, language):
        self.save(language=language)

    def set_mode(self, mode):
        self.spammer.configure(mode=mode)
        self.save(mode=mode)

    def set_action(self, action):
        self.spammer.configure(action=action)
        self.save(action=action)

    def change_interval(self, direction):
        self.spammer.configure(interval_ms=self.spammer.interval_ms + direction * INTERVAL_STEP_MS)
        self.save(interval_ms=self.spammer.interval_ms)

    def start_capture(self):
        self.capturing, self.hotkey_taken = True, None
        self.listener.suspend()
        self.root.focus_force()  # windows without a title bar only get keys once focused explicitly
        self.render()

    def cancel_capture(self):
        self.capturing = False
        self.listener.set(self.prefs["hotkey_vk"], self.prefs["hotkey_mods"])
        self.render()

    def open_log(self):
        if os.path.exists(self.log_path):
            os.startfile(self.log_path)

    def handle_event(self, event):
        if event[0] == "toggle":
            self.toggle()
        elif event[0] == "hotkey":
            _, ok, vk, mods = event
            if ok:
                self.hotkey_registered, self.hotkey_taken = True, None
                if (vk, mods) != (self.prefs["hotkey_vk"], self.prefs["hotkey_mods"]):
                    self.save(hotkey_vk=vk, hotkey_mods=mods)
            else:
                self.hotkey_taken = winapi.hotkey_label(vk, mods)
                if (vk, mods) == (self.prefs["hotkey_vk"], self.prefs["hotkey_mods"]):
                    self.hotkey_registered = False

    def tick(self):
        while not self.events.empty():
            self.handle_event(self.events.get_nowait())
        s = self.spammer
        view = (s.active.is_set(), s.status, s.stop_reason, s.game_hwnd is not None, s.presses,
                self.capturing, self.hotkey_registered, self.hotkey_taken)
        if view != self._view:
            self._view = view
            self.render()
        self.root.after(TICK_MS, self.tick)

    def minimize(self):
        self.set_hover(None)
        if self.frame:
            winapi.minimize_window(self.frame)

    def close(self):
        self.spammer.stop()
        self.spammer.release_game()
        engine.log("Closed")
        self.root.destroy()


def run(prefs, prefs_path, log_path):
    root = tk.Tk()
    root.withdraw()
    App(root, prefs, prefs_path, log_path).show()
    root.mainloop()
