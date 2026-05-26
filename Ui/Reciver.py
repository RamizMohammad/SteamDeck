import customtkinter as ctk
import json
import os
import platform
import random
import threading
import subprocess
import asyncio
import websockets
from PIL import Image, ImageDraw, ImageFilter, ImageTk
from tkinter import filedialog, messagebox, Canvas
from datetime import datetime
import time
import sys

PLATFORM = platform.system()

if PLATFORM == "Windows":
    import winreg

if PLATFORM != "Darwin":
    import pystray
    from pystray import MenuItem as item

# ============================
# CONFIGURATION
# ============================
APP_NAME   = "Linkium"
WIN_W, WIN_H = 1200, 760

if getattr(sys, 'frozen', False):
    BASE_PATH = os.path.dirname(sys.executable)
else:
    BASE_PATH = os.path.dirname(os.path.abspath(__file__))

if PLATFORM == "Windows":
    USER_DATA_DIR = os.path.join(os.getenv("APPDATA", ""), "Linkium")
elif PLATFORM == "Darwin":
    USER_DATA_DIR = os.path.expanduser("~/Library/Application Support/Linkium")
else:
    USER_DATA_DIR = os.path.expanduser("~/.config/Linkium")
os.makedirs(USER_DATA_DIR, exist_ok=True)

APP_DATA_FILE = os.path.join(USER_DATA_DIR, "apps_data.json")
CODE_FILE     = os.path.join(USER_DATA_DIR, "receiver_code.json")
SETTINGS_FILE = os.path.join(USER_DATA_DIR, "settings.json")
SERVER_URL    = "wss://api.server.linkium.space/ws"

# ============================
# APPLE / GLASSMORPHISM DESIGN TOKENS
# ============================
BG_ROOT         = "#090F1A"
BG_PANEL        = "#0D1520"

GLASS_0         = "#0A1422"
GLASS_1         = "#101C2E"
GLASS_2         = "#162236"
GLASS_3         = "#1A2840"
GLASS_SEL       = "#0D2245"
GLASS_MODAL     = "#0F1B2D"

BORDER_SUBTLE   = "#1D2F47"
BORDER_MID      = "#24384F"
BORDER_ACCENT   = "#2E82C8"
BORDER_GLOW     = "#3B9EE8"

BLUE            = "#2E82C8"
BLUE_BRIGHT     = "#3D96DE"
BLUE_DIM        = "#1A5F9C"

GREEN           = "#30D158"
RED             = "#FF453A"
AMBER           = "#FF9F0A"
TEAL            = "#5AC8FA"

T_WHITE         = "#FFFFFF"
T_BRIGHT        = "#E8EDF5"
T_MID           = "#8BA0BC"
T_DIM           = "#3D526A"
T_FAINT         = "#1E2D3D"

if PLATFORM == "Darwin":
    F_DISPLAY   = ("Helvetica Neue",   24)
    F_HERO      = ("Helvetica Neue",   18, "bold")
    F_TITLE     = ("Helvetica Neue",   13, "bold")
    F_LABEL     = ("Helvetica Neue",   11, "bold")
    F_BODY      = ("Helvetica Neue",   12)
    F_SMALL     = ("Helvetica Neue",   10)
    F_CAPTION   = ("Helvetica Neue",    9)
    F_MONO      = ("Menlo",            14, "bold")
    F_MONO_SM   = ("Menlo",            11)
else:
    F_DISPLAY   = ("Segoe UI Light",   24)
    F_HERO      = ("Segoe UI",         18, "bold")
    F_TITLE     = ("Segoe UI",         13, "bold")
    F_LABEL     = ("Segoe UI",         11, "bold")
    F_BODY      = ("Segoe UI",         12)
    F_SMALL     = ("Segoe UI",         10)
    F_CAPTION   = ("Segoe UI",          9)
    F_MONO      = ("Consolas",         14, "bold")
    F_MONO_SM   = ("Consolas",         11)

R_WINDOW        = 14
R_CARD          = 10
R_INNER         = 7
R_PILL          = 20

# ============================
# UTILITIES
# ============================
def load_apps_data():
    if os.path.exists(APP_DATA_FILE):
        try:
            with open(APP_DATA_FILE, "r") as f:
                data = json.load(f)
                apps = data.get("apps", {})
                if isinstance(apps, list):
                    fixed = {a["name"]: a["path"] for a in apps if "name" in a and "path" in a}
                    save_apps_data(fixed)
                    return fixed
                return apps if isinstance(apps, dict) else {}
        except Exception as e:
            print("Error loading apps:", e)
    return {}

def save_apps_data(apps):
    try:
        with open(APP_DATA_FILE, "w") as f:
            json.dump({"apps": apps}, f, indent=4)
    except Exception as e:
        print("Error saving apps:", e)

def ensure_default_files():
    if not os.path.exists(APP_DATA_FILE):
        with open(APP_DATA_FILE, "w") as f:
            json.dump({"apps": {}}, f, indent=4)
    if not os.path.exists(CODE_FILE):
        code = str(random.randint(10**9, (10**10) - 1))
        json.dump({"code": code}, open(CODE_FILE, "w"))
    if not os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "w") as f:
            json.dump({"startup_enabled": False}, f, indent=4)

def load_or_create_code():
    if os.path.exists(CODE_FILE):
        try:
            return json.load(open(CODE_FILE))["code"]
        except Exception:
            pass
    code = str(random.randint(10**9, (10**10) - 1))
    json.dump({"code": code}, open(CODE_FILE, "w"))
    return code

def regenerate_code():
    code = str(random.randint(10**9, (10**10) - 1))
    json.dump({"code": code}, open(CODE_FILE, "w"))
    return code

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"startup_enabled": False}

def save_settings(settings):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=4)

def set_startup(enabled):
    exe_path = os.path.abspath(sys.argv[0])
    if PLATFORM == "Windows":
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Run",
                                0, winreg.KEY_ALL_ACCESS) as key:
                if enabled:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}" --silent')
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
            return True
        except Exception as e:
            print(f"[Startup registry] {e}")
            return False
    elif PLATFORM == "Darwin":
        plist_dir  = os.path.expanduser("~/Library/LaunchAgents")
        plist_path = os.path.join(plist_dir, "space.linkium.Linkium.plist")
        os.makedirs(plist_dir, exist_ok=True)
        try:
            if enabled:
                plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>space.linkium.Linkium</string>
    <key>ProgramArguments</key>
    <array>
        <string>{exe_path}</string>
        <string>--silent</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>"""
                with open(plist_path, "w") as f:
                    f.write(plist)
                subprocess.run(["launchctl", "load", plist_path], check=False)
            else:
                if os.path.exists(plist_path):
                    subprocess.run(["launchctl", "unload", plist_path], check=False)
                    os.remove(plist_path)
            return True
        except Exception as e:
            print(f"[Startup LaunchAgent] {e}")
            return False
    return False

def center_window(win, w, h):
    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x  = (sw - w) // 2
    y  = (sh - h) // 2
    win.geometry(f"{w}x{h}+{x}+{y}")

# ============================
# GLASS WIDGET HELPERS
# ============================
def glass_frame(parent, **kw):
    defaults = dict(
        fg_color=GLASS_2,
        corner_radius=R_CARD,
        border_width=1,
        border_color=BORDER_SUBTLE
    )
    defaults.update(kw)
    return ctk.CTkFrame(parent, **defaults)

def apple_button(parent, text, command, width=130, icon="", color=BLUE):
    label = f"{icon}  {text}" if icon else text
    return ctk.CTkButton(
        parent, text=label, command=command,
        width=width, height=34,
        fg_color=color,
        hover_color=BLUE_BRIGHT if color == BLUE else color,
        text_color=T_WHITE,
        font=("Segoe UI", 12, "bold"),
        corner_radius=R_PILL
    )

def ghost_button(parent, text, command, width=100, color=BORDER_MID):
    return ctk.CTkButton(
        parent, text=text, command=command,
        width=width, height=32,
        fg_color="transparent",
        hover_color=GLASS_3,
        text_color=T_MID,
        font=F_SMALL,
        border_width=1,
        border_color=color,
        corner_radius=R_PILL
    )

def make_sfpro_mono():
    import tkinter.font as tkFont
    available = tkFont.families()
    for f in ("SF Mono", "JetBrains Mono", "Cascadia Code", "Consolas"):
        if f in available:
            return (f, 14, "bold")
    return ("Consolas", 14, "bold")

# ============================
# TRAY MANAGER
# ============================
class TrayManager:
    def __init__(self, app):
        self.app  = app
        self.icon = None

    def _make_icon_image(self):
        img_path = os.path.join(BASE_PATH, "assets", "RLogo.png")
        try:
            return Image.open(img_path).convert("RGBA")
        except Exception:
            size   = 64
            image  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            draw   = ImageDraw.Draw(image)
            draw.ellipse([2, 2, size-2, size-2], fill=(46, 130, 200, 240))
            draw.ellipse([4, 4, size//2, size//2+4], fill=(100, 180, 240, 60))
            return image

    def create_tray_icon(self):
        if PLATFORM == "Darwin":
            return  # pystray calls NSApplication.run() on a bg thread — fatal on macOS
        image = self._make_icon_image()
        menu  = (
            item("Open Linkium", self.show_app),
            item("Exit",         self.quit_app),
        )
        self.icon = pystray.Icon("Linkium", image, "Linkium", menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    def show_app(self):
        self.app.deiconify()
        self.app.lift()
        self.app.focus_force()

    def quit_app(self):
        if self.icon:
            self.icon.stop()
        self.app._shutdown()

# ============================
# RECEIVER THREAD
# ============================
class ReceiverThread(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app               = app
        self.running           = True
        self.connection_status = "Disconnected"
        self.code              = load_or_create_code()
        self.reconnect_event   = threading.Event()
        self.lock              = threading.Lock()

    async def connect_ws(self):
        try:
            async with websockets.connect(SERVER_URL) as ws:
                await ws.send(json.dumps({"role": "receiver", "code": self.code}))
                self.connection_status = "Connected"
                self.app.after(0, self.app.update_status, "Connected")
                self.app.after(0, self.app.log, f"Connected · code {self.code}", "ok")

                while self.running:
                    if self.reconnect_event.is_set():
                        self.app.after(0, self.app.log, "Reconnect requested…", "info")
                        break
                    try:
                        recv_task = asyncio.create_task(ws.recv())
                        done, _   = await asyncio.wait({recv_task}, timeout=1.0)
                        if recv_task in done:
                            msg = recv_task.result()
                            await self.handle_message(ws, json.loads(msg))
                        else:
                            recv_task.cancel()
                    except websockets.exceptions.ConnectionClosed:
                        self.app.after(0, self.app.log, "Server closed connection", "error")
                        break
                    except Exception as e:
                        self.app.after(0, self.app.log, f"Error: {e}", "error")
                        await asyncio.sleep(0.5)
        except Exception as e:
            self.app.after(0, self.app.log, f"Connection error: {e}", "error")
            self.connection_status = "Disconnected"
            self.app.after(0, self.app.update_status, "Disconnected")

    async def handle_message(self, ws, data):
        cmd             = data.get("command")
        latest_programs = load_apps_data()

        if cmd == "get_programs":
            await ws.send(json.dumps({
                "programs": [{"name": n, "path": p} for n, p in latest_programs.items()]
            }))
            self.app.after(0, self.app.log, "Program list sent", "info")

        elif cmd == "open":
            prog = data.get("program")
            if prog in latest_programs:
                try:
                    path = latest_programs[prog]
                    if PLATFORM == "Darwin":
                        subprocess.Popen(["open", path])
                    else:
                        subprocess.Popen(path, shell=True)
                    self.app.after(0, self.app.log, f"Opened {prog}", "ok")
                except Exception as e:
                    self.app.after(0, self.app.log, f"Failed to open {prog}: {e}", "error")
            else:
                self.app.after(0, self.app.log, f"Unknown program: {prog}", "error")

        elif cmd == "regenerate_code":
            new_code = regenerate_code()
            with self.lock:
                self.code = new_code
            await ws.send(json.dumps({"new_code": new_code}))
            self.app.after(0, self.app.update_code, new_code)
            self.app.after(0, self.app.log, f"Code regenerated remotely: {new_code}", "info")
            self.reconnect_event.set()

    def run(self):
        asyncio.run(self.run_loop())

    async def run_loop(self):
        while self.running:
            self.reconnect_event.clear()
            await self.connect_ws()
            if not self.running:
                break
            if self.reconnect_event.is_set():
                self.app.after(0, self.app.log, "Reconnecting with updated code…", "info")
                await asyncio.sleep(0.3)
                continue
            self.app.after(0, self.app.log, "Disconnected — retrying in 3 s…", "info")
            self.connection_status = "Disconnected"
            self.app.after(0, self.app.update_status, "Disconnected")
            await asyncio.sleep(3)

    def stop(self):
        self.running = False
        self.reconnect_event.set()

    def trigger_reconnect(self, new_code):
        with self.lock:
            self.code = new_code
        self.reconnect_event.set()


# ============================
# ANIMATED CANVAS SPLASH SCREEN
# ============================
def show_splash():
    """
    Animated canvas splash — smooth progress bar, spinning arc,
    bouncing dot indicator, status messages. ~3.2 s duration.
    Matches the app's deep navy / blue glassmorphism theme.
    """
    import tkinter as tk

    W, H = 440, 300
    root = tk.Tk()
    root.overrideredirect(True)
    root.configure(bg=BG_ROOT)
    root.attributes("-topmost", True)
    root.update_idletasks()
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2}")
    root.lift()

    cv = Canvas(root, width=W, height=H, bg=BG_ROOT,
                highlightthickness=0, bd=0)
    cv.pack(fill="both", expand=True)

    # ── Helpers ────────────────────────────────────────────────────────────
    def rrect(x1, y1, x2, y2, r=12, **kw):
        pts = [x1+r, y1, x2-r, y1, x2, y1, x2, y1+r,
               x2, y2-r, x2, y2, x2-r, y2, x1+r, y2,
               x1, y2, x1, y2-r, x1, y1+r, x1, y1]
        return cv.create_polygon(pts, smooth=True, **kw)

    # ── Shadow ─────────────────────────────────────────────────────────────
    rrect(8, 8, W-8, H-8, r=20, fill="#04080F", outline="")

    # ── Card ───────────────────────────────────────────────────────────────
    rrect(2, 2, W-2, H-2, r=18,
          fill=GLASS_1, outline=BORDER_MID, width=1)

    # ── Blue accent top stripe ─────────────────────────────────────────────
    rrect(2, 2, W-2, 5, r=0, fill=BLUE, outline="")

    # ── Subtle inner glow behind logo area ────────────────────────────────
    rrect(2, 2, W-2, 50, r=0, fill=GLASS_0, outline="")

    # ── Logo ──────────────────────────────────────────────────────────────
    logo_img_ref = [None]
    try:
        raw = Image.open(os.path.join(BASE_PATH, "assets", "RLogo.png"))
        raw = raw.resize((58, 58), Image.LANCZOS)
        logo_img_ref[0] = ImageTk.PhotoImage(raw)
        cv.create_image(W // 2, 82, image=logo_img_ref[0], anchor="center")
    except Exception:
        # Fallback: painted circle icon
        rrect(W//2-29, 53, W//2+29, 111, r=14,
              fill=GLASS_2, outline=BORDER_ACCENT, width=1)
        cv.create_text(W//2, 82, text="L",
                       font=("Segoe UI Semibold", 24), fill=BLUE_BRIGHT)

    # ── App name ───────────────────────────────────────────────────────────
    cv.create_text(W//2, 122, text="Linkium",
                   font=("Segoe UI Light", 27), fill=T_BRIGHT, anchor="center")
    cv.create_text(W//2, 145, text="Remote Application Launcher",
                   font=("Segoe UI", 10), fill=T_FAINT, anchor="center")

    # ── Progress bar track ────────────────────────────────────────────────
    BX1, BY, BX2, BH = 50, 182, W-50, 4
    cv.create_rectangle(BX1, BY, BX2, BY+BH,
                        fill=GLASS_2, outline="", width=0)
    bar      = cv.create_rectangle(BX1, BY, BX1, BY+BH,
                                   fill=BLUE, outline="", width=0)
    bar_glow = cv.create_rectangle(BX1, BY, BX1, BY+1,
                                   fill=TEAL, outline="")

    # ── Spinner arc ───────────────────────────────────────────────────────
    SX, SY, SR = 40, 212, 7
    spinner = cv.create_arc(SX-SR, SY-SR, SX+SR, SY+SR,
                             start=0, extent=260, style="arc",
                             outline=BLUE, width=2)

    # ── Status text ───────────────────────────────────────────────────────
    status = cv.create_text(SX+SR+10, SY, text="Starting up…",
                             font=("Consolas", 9), fill=T_DIM, anchor="w")

    # ── Animated dots ─────────────────────────────────────────────────────
    dots = []
    DOT_COLORS = [BLUE, BLUE_BRIGHT, TEAL, GLASS_3]
    for i in range(4):
        dx = BX1 + i * 22 + 10
        d  = cv.create_oval(dx-3, BY+14, dx+3, BY+20,
                            fill=GLASS_2, outline="")
        dots.append(d)

    # ── Version ───────────────────────────────────────────────────────────
    cv.create_text(W-14, H-12, text="v1.2.0",
                   font=("Segoe UI", 8), fill=T_FAINT, anchor="se")

    # ── Status messages mapped to progress % ──────────────────────────────
    MSGS = [
        (0.00, "Starting up…"),
        (0.18, "Loading configuration…"),
        (0.42, "Initialising services…"),
        (0.66, "Establishing connection…"),
        (0.90, "Almost ready…"),
        (0.98, "Ready."),
    ]

    # ── Animation loop ────────────────────────────────────────────────────
    TOTAL_MS = 3200
    TICK_MS  = 16
    STEPS    = TOTAL_MS // TICK_MS
    BW       = BX2 - BX1

    _t   = [0]
    _ang = [0.0]
    _dot = [0]

    def frame():
        n = _t[0]
        if n > STEPS:
            root.destroy()
            return

        pct  = min(n / STEPS, 1.0)
        ease = 1 - (1 - pct) ** 2.5          # ease-out cubic
        fx   = BX1 + int(BW * ease)

        # Progress bar
        cv.coords(bar,      BX1, BY, fx, BY+BH)
        cv.coords(bar_glow, BX1, BY, fx, BY+1)

        # Spinner
        _ang[0] = (_ang[0] + 7) % 360
        cv.itemconfig(spinner, start=_ang[0])

        # Dots
        di     = (_dot[0] // 8) % 4
        _dot[0] += 1
        for i, d in enumerate(dots):
            cv.itemconfig(d, fill=DOT_COLORS[i] if i == di else GLASS_2)

        # Status message
        for thr, msg in reversed(MSGS):
            if pct >= thr:
                cv.itemconfig(status, text=msg)
                break

        _t[0] += 1
        root.after(TICK_MS, frame)

    root.after(60, frame)
    root.mainloop()
    # Break all circular refs so the Tcl interpreter is collected here
    # (on the main thread) rather than later inside a background thread.
    logo_img_ref[0] = None
    try:
        root.destroy()
    except Exception:
        pass


# ============================
# MAIN APPLICATION
# ============================
class LinkiumApp(ctk.CTk):
    def __init__(self, silent=False):
        super().__init__()

        ctk.set_appearance_mode("Dark")
        self.title(APP_NAME)
        self.resizable(False, False)
        self.configure(fg_color=BG_ROOT)

        center_window(self, WIN_W, WIN_H)

        global F_MONO
        F_MONO = make_sfpro_mono()

        self.settings         = load_settings()
        self.programs         = load_apps_data()
        self.selected_program = None
        self.pair_code        = load_or_create_code()
        self.receiver_thread  = None
        self._selected_card   = None

        self.tray = TrayManager(self)
        if silent:
            self.withdraw()
        self.after(500, self.tray.create_tray_icon)

        self._build_layout()

        if self.settings.get("startup_enabled"):
            self.startup_switch.select()
        else:
            self.startup_switch.deselect()

        self.start_receiver_thread()

    # ────────────────────────────────────────
    # LAYOUT
    # ────────────────────────────────────────
    def _build_layout(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_topbar()
        self._build_body()

    def _build_topbar(self):
        bar = ctk.CTkFrame(self, height=56, fg_color=GLASS_0,
                           corner_radius=0, border_width=0)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)

        ctk.CTkFrame(bar, height=1, fg_color=BORDER_SUBTLE,
                     corner_radius=0).place(relx=0, rely=1.0,
                                            anchor="sw", relwidth=1.0)

        # LEFT: traffic-light dots + brand
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", padx=(18, 0))

        for clr in (RED, AMBER, GREEN):
            d = ctk.CTkFrame(left, width=12, height=12,
                             fg_color=clr, corner_radius=6)
            d.pack(side="left", padx=3, pady=22)
            d.pack_propagate(False)

        ctk.CTkFrame(left, width=1, height=24,
                     fg_color=BORDER_SUBTLE).pack(side="left", padx=16, pady=16)

        ctk.CTkLabel(left, text="LINKIUM",
                     font=("Segoe UI", 13, "bold"),
                     text_color=T_BRIGHT).pack(side="left")

        # CENTRE: pair-code pill
        code_pill = ctk.CTkFrame(bar, fg_color=GLASS_2, corner_radius=R_PILL,
                                  border_width=1, border_color=BORDER_MID)
        code_pill.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(code_pill, text="CODE",
                     font=("Segoe UI", 9, "bold"),
                     text_color=T_DIM).pack(side="left", padx=(14, 5))

        self.code_label = ctk.CTkLabel(code_pill, text=self.pair_code,
                                        font=F_MONO,
                                        text_color=BLUE_BRIGHT)
        self.code_label.pack(side="left")

        ctk.CTkFrame(code_pill, width=1, height=16,
                     fg_color=BORDER_SUBTLE).pack(side="left", padx=10)

        ctk.CTkButton(
            code_pill, text="⎘", width=28, height=28,
            fg_color="transparent", hover_color=GLASS_3,
            text_color=T_MID, corner_radius=R_INNER, font=("Segoe UI", 12),
            border_width=0, command=self.copy_code
        ).pack(side="left", padx=(0, 4))

        apple_button(code_pill, "↻  Regen", self.regenerate_code_ui,
                     width=90, color=BLUE_DIM).pack(side="left", padx=4, pady=6)

        # RIGHT: status + autostart
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=(0, 20))

        self.startup_switch = ctk.CTkSwitch(
            right, text="Autostart",
            font=F_CAPTION, text_color=T_DIM,
            progress_color=BLUE, button_color=T_WHITE,
            onvalue=True, offvalue=False,
            command=self.toggle_startup,
            width=44, height=22
        )
        self.startup_switch.pack(side="right", padx=(12, 0))

        ctk.CTkFrame(right, width=1, height=20,
                     fg_color=BORDER_SUBTLE).pack(side="right", padx=14)

        status_pill = ctk.CTkFrame(right, fg_color=GLASS_2,
                                    corner_radius=R_PILL, border_width=1,
                                    border_color=BORDER_SUBTLE)
        status_pill.pack(side="right")

        self.status_dot = ctk.CTkLabel(status_pill, text="●",
                                        font=("Segoe UI", 8),
                                        text_color=RED)
        self.status_dot.pack(side="left", padx=(10, 4), pady=6)

        self.status_label = ctk.CTkLabel(status_pill, text="Offline",
                                          font=("Segoe UI", 10),
                                          text_color=T_DIM)
        self.status_label.pack(side="left", padx=(0, 12))

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=14, pady=(12, 0))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._build_sidebar(body)
        self._build_main(body)
        self._build_logger(body)

    def _build_sidebar(self, parent):
        sidebar = ctk.CTkFrame(parent, width=240, fg_color=GLASS_1,
                               corner_radius=R_WINDOW, border_width=1,
                               border_color=BORDER_SUBTLE)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, 10))
        sidebar.grid_propagate(False)

        hdr = ctk.CTkFrame(sidebar, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(16, 10))

        ctk.CTkLabel(hdr, text="APPLICATIONS",
                     font=("Segoe UI", 9, "bold"),
                     text_color=T_DIM).pack(side="left")

        self.app_count_badge = ctk.CTkLabel(
            hdr, text="0", font=("Segoe UI", 9, "bold"),
            text_color=T_WHITE,
            fg_color=BLUE, corner_radius=R_PILL,
            width=22, height=18
        )
        self.app_count_badge.pack(side="right")

        ctk.CTkFrame(sidebar, height=1, fg_color=BORDER_SUBTLE,
                     corner_radius=0).pack(fill="x", padx=0)

        self.app_list = ctk.CTkScrollableFrame(
            sidebar, fg_color="transparent",
            scrollbar_button_color=BORDER_SUBTLE,
            scrollbar_button_hover_color=BORDER_MID
        )
        self.app_list.pack(fill="both", expand=True, padx=6, pady=6)

        ctk.CTkFrame(sidebar, height=1, fg_color=BORDER_SUBTLE,
                     corner_radius=0).pack(fill="x")

        apple_button(sidebar, "Add App", self.add_app_dialog,
                     width=208, icon="+").pack(padx=16, pady=12, fill="x")

        self.refresh_sidebar()

    def _build_main(self, parent):
        main = ctk.CTkFrame(parent, fg_color=GLASS_1,
                            corner_radius=R_WINDOW, border_width=1,
                            border_color=BORDER_SUBTLE)
        main.grid(row=0, column=1, sticky="nsew", pady=(0, 10))

        inner = ctk.CTkFrame(main, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=40, pady=40)

        icon_bg = ctk.CTkFrame(inner, width=88, height=88,
                                fg_color=GLASS_2, corner_radius=22,
                                border_width=1, border_color=BORDER_MID)
        icon_bg.pack(pady=(20, 20))
        icon_bg.pack_propagate(False)

        self.app_icon_label = ctk.CTkLabel(
            icon_bg, text="◈",
            font=("Segoe UI", 36),
            text_color=T_FAINT
        )
        self.app_icon_label.pack(expand=True)

        self.app_name_label = ctk.CTkLabel(
            inner, text="No Application Selected",
            font=("Segoe UI Light", 22),
            text_color=T_MID
        )
        self.app_name_label.pack()

        self.app_path_label = ctk.CTkLabel(
            inner, text="Choose an app from the sidebar to get started",
            font=F_SMALL, text_color=T_DIM
        )
        self.app_path_label.pack(pady=(6, 0))

        ctk.CTkFrame(inner, height=1, fg_color=BORDER_SUBTLE,
                     corner_radius=0).pack(fill="x", pady=30)

        btn_row = ctk.CTkFrame(inner, fg_color="transparent")
        btn_row.pack()

        self.open_btn = apple_button(btn_row, "Launch", self.launch_app,
                                      width=120, icon="▶")
        self.open_btn.pack(side="left", padx=6)
        self.open_btn.configure(state="disabled",
                                fg_color=GLASS_2, hover_color=GLASS_2,
                                text_color=T_DIM, border_width=1,
                                border_color=BORDER_SUBTLE)

        self.edit_btn = ghost_button(btn_row, "Edit Path", self.edit_app, width=100)
        self.edit_btn.pack(side="left", padx=6)
        self.edit_btn.configure(state="disabled")

        self.del_btn = ctk.CTkButton(
            btn_row, text="Remove",
            command=self.delete_app,
            width=100, height=32,
            fg_color="transparent",
            hover_color="#2A0812",
            text_color=RED,
            font=F_SMALL,
            border_width=1, border_color="#3A0F1A",
            corner_radius=R_PILL,
            state="disabled"
        )
        self.del_btn.pack(side="left", padx=6)

    def _build_logger(self, parent):
        log_frame = ctk.CTkFrame(parent, fg_color=GLASS_1,
                                  corner_radius=R_WINDOW, border_width=1,
                                  border_color=BORDER_SUBTLE, height=140)
        log_frame.grid(row=1, column=1, sticky="ew", pady=(0, 12))
        log_frame.grid_propagate(False)

        hdr = ctk.CTkFrame(log_frame, fg_color="transparent", height=30)
        hdr.pack(fill="x", padx=16, pady=(10, 0))

        ctk.CTkLabel(hdr, text="ACTIVITY",
                     font=("Segoe UI", 9, "bold"),
                     text_color=T_DIM).pack(side="left")

        ghost_button(hdr, "Clear", self._clear_log, width=52).pack(side="right")

        self.log_box = ctk.CTkTextbox(
            log_frame, height=82,
            fg_color="transparent",
            font=F_MONO_SM,
            text_color=T_MID,
            scrollbar_button_color=BORDER_SUBTLE,
            scrollbar_button_hover_color=BORDER_MID,
            border_width=0, wrap="word"
        )
        self.log_box.pack(fill="both", expand=True, padx=14, pady=(4, 10))
        self.log_box.configure(state="disabled")
        self.log("Linkium initialised", "ok")

    # ────────────────────────────────────────
    # SIDEBAR
    # ────────────────────────────────────────
    def refresh_sidebar(self):
        for w in self.app_list.winfo_children():
            w.destroy()

        count = len(self.programs)
        self.app_count_badge.configure(text=str(count))

        for name, path in self.programs.items():
            card = ctk.CTkFrame(self.app_list, fg_color=GLASS_2,
                                corner_radius=R_INNER, border_width=1,
                                border_color=BORDER_SUBTLE, height=48)
            card.pack(fill="x", pady=2, padx=2)
            card.pack_propagate(False)

            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=10)

            badge = ctk.CTkFrame(inner, width=28, height=28,
                                  fg_color=GLASS_3, corner_radius=7,
                                  border_width=1, border_color=BORDER_MID)
            badge.pack(side="left", pady=10, padx=(0, 10))
            badge.pack_propagate(False)

            ctk.CTkLabel(badge, text=name[0].upper(),
                         font=("Segoe UI", 11, "bold"),
                         text_color=BLUE_BRIGHT).pack(expand=True)

            name_lbl = ctk.CTkLabel(inner, text=name, anchor="w",
                                    font=("Segoe UI", 11),
                                    text_color=T_BRIGHT)
            name_lbl.pack(side="left", fill="x", expand=True)

            chevron = ctk.CTkLabel(inner, text="›", font=("Segoe UI", 14),
                                    text_color=T_DIM)
            chevron.pack(side="right")

            def _enter(e, c=card, n=name):
                if n != self.selected_program:
                    c.configure(fg_color=GLASS_3, border_color=BORDER_MID)

            def _leave(e, c=card, n=name):
                if n != self.selected_program:
                    c.configure(fg_color=GLASS_2, border_color=BORDER_SUBTLE)

            def _click(e, n=name, c=card):
                self.select_app(n, c)

            for widget in [card, inner, badge, name_lbl, chevron]:
                widget.bind("<Enter>",    _enter)
                widget.bind("<Leave>",    _leave)
                widget.bind("<Button-1>", _click)

        if count == 0:
            ctk.CTkLabel(self.app_list,
                         text="No apps added yet",
                         font=F_SMALL, text_color=T_DIM).pack(pady=40)

    def select_app(self, name, widget):
        if self._selected_card:
            try:
                self._selected_card.configure(fg_color=GLASS_2,
                                               border_color=BORDER_SUBTLE)
            except Exception:
                pass

        self.selected_program = name
        self._selected_card   = widget
        widget.configure(fg_color=GLASS_SEL, border_color=BORDER_ACCENT)

        self.app_icon_label.configure(text=name[0].upper(), text_color=BLUE_BRIGHT,
                                       font=("Segoe UI", 32, "bold"))
        self.app_name_label.configure(text=name, text_color=T_BRIGHT)
        self.app_path_label.configure(text=self.programs[name], text_color=T_DIM)

        self.open_btn.configure(state="normal",
                                fg_color=BLUE, hover_color=BLUE_BRIGHT,
                                text_color=T_WHITE, border_width=0)
        self.edit_btn.configure(state="normal")
        self.del_btn.configure(state="normal")

    # ────────────────────────────────────────
    # APP OPERATIONS
    # ────────────────────────────────────────
    def add_app_dialog(self):
        self.show_app_dialog("add")

    def edit_app(self, name=None):
        target = name or self.selected_program
        if not target:
            return
        self.show_app_dialog("edit", target)

    def show_app_dialog(self, mode, name=None):
        DW, DH = 460, 330
        dialog = ctk.CTkToplevel(self)
        dialog.title("")
        dialog.geometry(f"{DW}x{DH}")
        dialog.configure(fg_color=BG_ROOT)
        dialog.grab_set()
        dialog.resizable(False, False)
        center_window(dialog, DW, DH)

        card = ctk.CTkFrame(dialog, fg_color=GLASS_MODAL,
                            corner_radius=16, border_width=1,
                            border_color=BORDER_MID)
        card.pack(fill="both", expand=True, padx=1, pady=1)

        title_text = "Add Application" if mode == "add" else f"Edit  ·  {name}"
        ctk.CTkLabel(card, text=title_text, font=F_TITLE,
                     text_color=T_BRIGHT).pack(pady=(22, 14), padx=24, anchor="w")

        ctk.CTkFrame(card, height=1, fg_color=BORDER_SUBTLE).pack(fill="x", padx=24)

        ctk.CTkLabel(card, text="APPLICATION NAME",
                     font=("Segoe UI", 9, "bold"),
                     text_color=T_DIM).pack(anchor="w", padx=24, pady=(14, 3))

        name_entry = ctk.CTkEntry(
            card, width=400, height=36,
            fg_color=GLASS_2, border_color=BORDER_MID,
            text_color=T_BRIGHT, font=F_BODY,
            corner_radius=R_INNER
        )
        name_entry.pack(padx=24)

        ctk.CTkLabel(card, text="EXECUTABLE PATH",
                     font=("Segoe UI", 9, "bold"),
                     text_color=T_DIM).pack(anchor="w", padx=24, pady=(12, 3))

        path_row = ctk.CTkFrame(card, fg_color="transparent")
        path_row.pack(padx=24, fill="x")

        path_entry = ctk.CTkEntry(
            path_row, height=36,
            fg_color=GLASS_2, border_color=BORDER_MID,
            text_color=T_BRIGHT, font=F_BODY,
            corner_radius=R_INNER
        )
        path_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def browse():
            if PLATFORM == "Darwin":
                ft = [("Applications", "*.app"), ("All Files", "*.*")]
            else:
                ft = [("Executables", "*.exe"), ("All Files", "*.*")]
            f = filedialog.askopenfilename(filetypes=ft)
            if f:
                path_entry.delete(0, "end")
                path_entry.insert(0, f)

        ghost_button(path_row, "Browse", browse, width=80).pack(side="left")

        if mode == "edit" and name:
            name_entry.insert(0, name)
            path_entry.insert(0, self.programs[name])

        def save():
            n = name_entry.get().strip()
            p = path_entry.get().strip()
            if not n or not p:
                messagebox.showwarning("Required", "Both fields are required.",
                                       parent=dialog)
                return
            if mode == "edit" and name and name != n:
                self.programs.pop(name, None)
            self.programs[n] = p
            save_apps_data(self.programs)
            self.refresh_sidebar()
            dialog.destroy()
            self.log(f"Saved · {n}", "ok")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(pady=20)
        apple_button(btn_row, "Save", save, width=130).pack(side="left", padx=6)
        ghost_button(btn_row, "Cancel", dialog.destroy, width=100).pack(side="left", padx=6)

    def delete_app(self):
        name = self.selected_program
        if not name:
            return
        if messagebox.askyesno("Remove Application",
                               f'Remove "{name}" from Linkium?', icon="warning"):
            self.programs.pop(name, None)
            save_apps_data(self.programs)
            self.selected_program = None
            self._selected_card   = None
            self.refresh_sidebar()
            self.app_icon_label.configure(text="◈", text_color=T_FAINT,
                                           font=("Segoe UI", 36))
            self.app_name_label.configure(text="No Application Selected",
                                           text_color=T_MID)
            self.app_path_label.configure(
                text="Choose an app from the sidebar to get started",
                text_color=T_DIM)
            for btn in (self.open_btn, self.edit_btn, self.del_btn):
                btn.configure(state="disabled")
            self.open_btn.configure(fg_color=GLASS_2, hover_color=GLASS_2,
                                     text_color=T_DIM, border_width=1,
                                     border_color=BORDER_SUBTLE)
            self.log(f"Removed · {name}", "info")

    def launch_app(self):
        name = self.selected_program
        if not name:
            return
        try:
            path = self.programs[name]
            if PLATFORM == "Darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(path, shell=True)
            self.log(f"Launched · {name}", "ok")
        except Exception as e:
            messagebox.showerror("Launch Error", f"Could not open {name}\n{e}")

    # ────────────────────────────────────────
    # STATUS & CODE
    # ────────────────────────────────────────
    def copy_code(self):
        self.clipboard_clear()
        self.clipboard_append(self.pair_code)
        self.log("Pair code copied to clipboard", "info")

    def update_code(self, new_code):
        self.pair_code = new_code
        self.code_label.configure(text=new_code)
        if self.receiver_thread:
            self.receiver_thread.trigger_reconnect(new_code)

    def regenerate_code_ui(self):
        new_code = regenerate_code()
        self.update_code(new_code)
        self.log(f"New code · {new_code}", "info")

    def update_status(self, status):
        if status == "Connected":
            self.status_dot.configure(text_color=GREEN)
            self.status_label.configure(text="Online", text_color=GREEN)
        else:
            self.status_dot.configure(text_color=RED)
            self.status_label.configure(text="Offline", text_color=T_DIM)

    def toggle_startup(self):
        enabled = bool(self.startup_switch.get())
        if set_startup(enabled):
            self.settings["startup_enabled"] = enabled
            save_settings(self.settings)
            self.log(f"Autostart {'enabled' if enabled else 'disabled'}", "info")
        else:
            messagebox.showerror("Error", "Could not modify startup setting.")

    # ────────────────────────────────────────
    # LOGGER
    # ────────────────────────────────────────
    def log(self, msg, level="info"):
        color_map = {"ok": GREEN, "error": RED, "info": T_MID}
        tag       = level
        ts        = datetime.now().strftime("%H:%M:%S")
        line      = f"  {ts}  {msg}\n"

        self.log_box.configure(state="normal")
        self.log_box.insert("end", line)
        self.log_box.tag_add(tag, f"end - {len(line) + 1}c", "end - 1c")
        self.log_box.tag_config(tag, foreground=color_map.get(level, T_MID))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    # ────────────────────────────────────────
    # RECEIVER
    # ────────────────────────────────────────
    def start_receiver_thread(self):
        self.receiver_thread = ReceiverThread(self)
        self.receiver_thread.start()

    # ────────────────────────────────────────
    # SHUTDOWN
    # ────────────────────────────────────────
    def _shutdown(self):
        if self.receiver_thread:
            self.receiver_thread.stop()
            self.receiver_thread.join(timeout=2)
        self.destroy()

    def on_closing(self):
        if hasattr(self, "tray") and self.tray.icon:
            self.withdraw()
            self.log("Minimised to tray", "info")
        else:
            self._shutdown()


# ============================
# ENTRY POINT
# ============================
if __name__ == "__main__":
    show_splash()
    import gc; gc.collect()  # force-collect splash Tk on main thread before threads start
    ensure_default_files()
    silent_mode = "--silent" in sys.argv
    app = LinkiumApp(silent_mode)
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()