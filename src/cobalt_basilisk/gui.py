"""Basilisk deck: the tkinter remote control for the Dify pipeline (amber-phosphor, cassette-futurism).

    python -m cobalt_basilisk                     # live (needs Dify keys in .env or basilisk.ini)
    python -m cobalt_basilisk --replay LOG.json   # replay a saved run log (no network, no tokens)
    python -m cobalt_basilisk --rfp FILE          # preload an RFP

The GUI owns the human gates (APPROVE / REVISE / EDIT / ESCALATE) and the run log; Dify does each step.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .pipeline import INI_KEYS, LED, STAGES, is_mandatory, risk_flag, Replay, Session, call_stage, demo_dir, firm_pack, load_config, \
    missing_keys, needs_model, read_document, save_ini, user_dir

# ---------------------------------------------------------------- palette

BG = "#0d0a05"
PANEL = "#17110a"
AMBER = "#ffb000"
TEXT = "#ffcf66"
DIM = "#8a5f00"      # borders and rules only; too dark for text (3.5:1)
MUTED = "#c9973a"    # secondary text, 7.5:1 on BG
OFF = "#8c6a30"      # disabled buttons / locked stages, 4:1 on BG
FAINT = "#3a2906"    # fills: selected row, LED off
KEY_FACE = "#211910"  # transport key face
KEY_HI = "#5c4519"    # key bevel highlight
PAPER = "#efe3c2"     # cassette label (the one warm, physical material)
INK = "#2a2118"
RULE = "#c8402f"
GROQ_DAILY_CAP = 200_000
VERSION = "0.1.0"
LED_COLOURS = {"ok": "#7dff7a", "warn": "#ffb000", "bad": "#ff6b5e", "human": "#4fd8ff", "off": FAINT}
STAGE_LED = {"APPROVE": "ok", "ESCALATE": "human"}


def blend(fg: str, bg: str, t: float) -> str:
    """Mix colour fg into bg by t (0 = bg, 1 = fg). Tk has no alpha, so glows are painted in blended rings."""
    a = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(y + (x - y) * t):02x}" for x, y in zip(a, b))


def draw_led(c: tk.Canvas, cx: float, cy: float, r: float, colour: str, bg: str, on: bool = True):
    """A lit LED: soft halo, dark bezel, coloured lens, hot centre, glint. Off: a dark lens in its bezel."""
    if on:
        for k, t in ((2.3, 0.10), (1.8, 0.22), (1.4, 0.40)):
            c.create_oval(cx - r * k, cy - r * k, cx + r * k, cy + r * k, fill=blend(colour, bg, t), outline="")
    c.create_oval(cx - r - 1.5, cy - r - 1.5, cx + r + 1.5, cy + r + 1.5, fill="#000000", outline="")
    lens = colour if on else blend(colour, "#000000", 0.18)
    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=lens, outline="")
    if on:
        h = r * 0.55
        c.create_oval(cx - h, cy - h, cx + h, cy + h, fill=blend("#ffffff", colour, 0.35), outline="")
    g = max(1.2, r * 0.32)
    gx, gy = cx - r * 0.42, cy - r * 0.42
    c.create_oval(gx - g, gy - g, gx + g, gy + g, fill=blend("#ffffff", lens, 0.75 if on else 0.15), outline="")


def glow_text(c: tk.Canvas, x, y, text, font, colour, bg, anchor="center", spread=3):
    """Phosphor bloom: dim copies of the text in rings around it, brightest closest, then the text itself."""
    for d in range(spread, 0, -1):
        col = blend(colour, bg, 0.06 + 0.16 * (spread - d) / max(1, spread - 1))
        for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d), (d, d), (-d, -d), (d, -d), (-d, d)):
            c.create_text(x + dx, y + dy, text=text, fill=col, font=font, anchor=anchor)
    return c.create_text(x, y, text=text, fill=colour, font=font, anchor=anchor)


class Key(tk.Canvas):
    """A cassette-deck transport key: drawn glyph, plain word underneath, bevel that inverts when pressed or held."""

    def __init__(self, parent, glyph: str, word: str, cmd, font: str, accent: str = AMBER, width: int = 92):
        super().__init__(parent, width=width, height=60, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.glyph, self.word, self.cmd, self.font, self.accent = glyph, word, cmd, font, accent
        self.enabled, self.held, self.pressed = True, False, False
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<ButtonRelease-1>", self._up)
        self.bind("<Leave>", lambda e: self._set_pressed(False))
        self.draw()

    def set_state(self, enabled: bool, held: bool = False):
        if (enabled, held) != (self.enabled, self.held):
            self.enabled, self.held = enabled, held
            self.configure(cursor="hand2" if enabled else "arrow")
            self.draw()

    def _set_pressed(self, v):
        if v != self.pressed:
            self.pressed = v
            self.draw()

    def _down(self, e):
        if self.enabled:
            self._set_pressed(True)

    def _up(self, e):
        fire = self.pressed and self.enabled and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self._set_pressed(False)
        if fire:
            self.cmd()

    def draw(self):
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        down = self.pressed or self.held
        face = FAINT if down else KEY_FACE
        hi, lo = ("#000000", KEY_HI) if down else (KEY_HI, "#000000")
        self.create_rectangle(1, 1, w - 2, h - 2, fill=face, outline="")
        self.create_line(1, h - 2, 1, 1, w - 2, 1, fill=hi, width=2)          # top-left edge
        self.create_line(w - 2, 1, w - 2, h - 2, 1, h - 2, fill=lo, width=2)  # bottom-right edge
        col = (self.accent if self.enabled else OFF)
        if self.held:
            draw_led(self, w - 11, 11, 3, self.accent, face)  # lit key LED
        d = 1 if down else 0
        self._glyph(w // 2 + d, 22 + d, col)
        self.create_text(w // 2 + d, h - 13 + d, text=self.word, fill=MUTED if self.enabled else OFF,
                         font=(self.font, 8, "bold"))

    def _glyph(self, x, y, col):
        g = self.glyph
        if g == "play":
            self.create_polygon(x - 7, y - 9, x - 7, y + 9, x + 9, y, fill=col, outline="")
        elif g == "rew":
            for dx in (-8, 2):
                self.create_polygon(x + dx + 8, y - 8, x + dx + 8, y + 8, x + dx - 2, y, fill=col, outline="")
        elif g == "rec":
            self.create_oval(x - 8, y - 8, x + 8, y + 8, fill=col, outline="")
        elif g == "eject":
            self.create_polygon(x - 10, y + 2, x + 10, y + 2, x, y - 9, fill=col, outline="")
            self.create_rectangle(x - 10, y + 6, x + 10, y + 9, fill=col, outline="")
        elif g == "edit":
            self.create_line(x - 8, y + 8, x + 7, y - 7, fill=col, width=4)
            self.create_line(x - 10, y + 10, x - 7, y + 7, fill=col, width=2)
        elif g == "back":
            self.create_rectangle(x - 11, y - 8, x - 8, y + 8, fill=col, outline="")
            self.create_polygon(x + 9, y - 8, x + 9, y + 8, x - 5, y, fill=col, outline="")


def pick_font(root) -> str:
    fams = set(tkfont.families(root))
    for f in ("JetBrains Mono", "DejaVu Sans Mono", "Consolas", "Menlo", "Courier New"):
        if f in fams:
            return f
    return "Courier"


def clip(s, n=110) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


class Deck:
    def __init__(self, root: tk.Tk, replay_path: str | None = None, rfp_path: str | None = None,
                 calm: bool = False, boot: bool = True):
        self.root = root
        self.cfg = load_config()
        self.session = Session()
        self.replay: Replay | None = None
        self.view = 1          # stage on screen
        self.unlocked = 1      # furthest stage reached
        self.busy = False
        self.q: queue.Queue = queue.Queue()
        self.angle = 0.0
        self.blink = False
        self.calm = tk.BooleanVar(value=calm)   # reduced motion: no boot, no spin, no roll
        self.tape_shown = 0.0                    # odometer position (animates toward tape_total)
        self.held_key: str | None = None

        self.font = pick_font(root)
        self.f_body = (self.font, 10)
        self.f_bold = (self.font, 10, "bold")
        self.f_title = (self.font, 15, "bold")
        self.f_counter = (self.font, 26, "bold")

        root.title("PROJECT COBALT BASILISK // RFP RESPONSE DECK")
        root.configure(bg=BG)
        root.geometry("1280x820")
        root.minsize(1220, 660)
        self._style()
        self._menu()
        self._header()
        self._footer()  # packed before the body so a short screen squeezes the table, not the gates/console
        self._body()

        root.after(100, self._poll)
        root.after(60, self._animate)
        root.after(500, self._blink)

        self.log("Deck ready. File > Open RFP to start, or File > Replay run log.")
        miss = missing_keys(self.cfg)
        if miss:
            self.log("Live mode is missing: " + ", ".join(miss) + ". Add them under Help > Settings. Replay still works.")
        if replay_path:
            self.open_replay(Path(replay_path))
        elif rfp_path:
            self.load_rfp(Path(rfp_path))
        self.render()
        self.tape_shown = float(self.tape_total)
        if boot and not self.calm.get():
            self.boot_sequence()
        else:
            for line, _ in self._boot_lines():
                if line.strip():
                    self.log(line)

    # ------------------------------------------------------------ construction

    def _style(self):
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure("Treeview", background=BG, fieldbackground=BG, foreground=TEXT, font=self.f_body,
                     rowheight=24, borderwidth=0)
        st.configure("Treeview.Heading", background=PANEL, foreground=AMBER, font=self.f_bold, relief="flat")
        st.map("Treeview", background=[("selected", FAINT)], foreground=[("selected", AMBER)])
        st.map("Treeview.Heading", background=[("active", FAINT)])
        st.configure("Vertical.TScrollbar", background=PANEL, troughcolor=BG, arrowcolor=DIM, bordercolor=BG)

    def _menu(self):
        m = tk.Menu(self.root, bg=PANEL, fg=TEXT, activebackground=AMBER, activeforeground=BG, tearoff=0)
        fm = tk.Menu(m, bg=PANEL, fg=TEXT, activebackground=AMBER, activeforeground=BG, tearoff=0)
        fm.add_command(label="Open RFP…", command=self.ask_rfp)
        fm.add_command(label="Open draft…", command=self.ask_draft)
        fm.add_separator()
        fm.add_command(label="Replay run log…", command=self.ask_replay)
        fm.add_command(label="New live session", command=self.new_session)
        fm.add_command(label="Show run-log folder", command=lambda: self.log(f"Run logs: {user_dir() / 'runs'}"))
        fm.add_separator()
        fm.add_command(label="Export matrix + draft…", command=self.ask_export)
        fm.add_separator()
        fm.add_command(label="Quit", command=self.root.destroy)
        m.add_cascade(label="File", menu=fm)
        vm = tk.Menu(m, bg=PANEL, fg=TEXT, activebackground=AMBER, activeforeground=BG, tearoff=0,
                     selectcolor=AMBER)
        vm.add_checkbutton(label="Reduce motion", variable=self.calm, command=self._draw_header)
        m.add_cascade(label="View", menu=vm)
        hm = tk.Menu(m, bg=PANEL, fg=TEXT, activebackground=AMBER, activeforeground=BG, tearoff=0)
        hm.add_command(label="Settings (Dify link and keys)…", command=self.settings)
        m.add_cascade(label="Help", menu=hm)
        self.root.config(menu=m)

    def _header(self):
        self.hdr = tk.Canvas(self.root, height=124, bg=PANEL, highlightthickness=0)
        self.hdr.pack(fill="x")
        self.hdr.bind("<Configure>", lambda e: self._draw_header())

    @property
    def tape_total(self) -> int:
        return sum(int(e.get("tokens") or 0) for e in self.session.events if e.get("kind") == "result")

    def _draw_header(self):
        c = self.hdr
        c.delete("all")
        w = c.winfo_width()
        c.create_line(0, 123, w, 123, fill=DIM)
        # cassette window: two reels joined by tape
        x0, cy, r = 24, 62, 32
        c.create_rectangle(x0 - 8, 18, x0 + 186, 106, outline=DIM, width=2)
        c.create_line(x0 + r, cy + r - 2, x0 + 146, cy + r - 2, fill=FAINT, width=6)
        for cx in (x0 + r, x0 + 146):
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=AMBER, width=2)
            c.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, outline=AMBER, width=2)
            for k in range(3):
                a = self.angle + k * 2 * math.pi / 3
                c.create_line(cx + 9 * math.cos(a), cy + 9 * math.sin(a),
                              cx + (r - 5) * math.cos(a), cy + (r - 5) * math.sin(a), fill=AMBER, width=3)
        # title
        tx = x0 + 208
        tfont = (self.font, 21, "bold")
        title = glow_text(c, tx, 32, "PROJECT COBALT BASILISK", tfont, AMBER, PANEL, anchor="w")
        # tilted BETA stamp after the title (code name: still in beta)
        bx = c.bbox(title)[2] + 34
        ang = math.radians(8)
        pts = []
        for px, py in ((-24, -9), (24, -9), (24, 9), (-24, 9)):
            pts += [bx + px * math.cos(ang) + py * math.sin(ang), 30 - px * math.sin(ang) + py * math.cos(ang)]
        c.create_polygon(pts, outline=RULE, fill="", width=2)
        c.create_text(bx, 30, text="BETA", fill=RULE, font=(self.font, 10, "bold"), angle=8)
        c.create_text(tx + 2, 58, text="RFP RESPONSE DECK  ·  MERIDIAN (FICTIONAL FIRM)",
                      fill=MUTED, font=self.f_bold, anchor="w")
        # cassette label (J-card strip) for the loaded RFP
        od_x = w - 540                       # left edge of the odometer block
        lx1, lx2 = tx, max(tx + 220, od_x - 28)
        c.create_rectangle(lx1, 76, lx2, 110, fill=PAPER, outline="#b9a77c")
        c.create_line(lx1 + 4, 83, lx2 - 4, 83, fill=RULE, width=2)
        c.create_line(lx1 + 4, 103, lx2 - 4, 103, fill="#c9b98f")
        side = "SIDE B · PLAYBACK" if self.replay else "SIDE A"
        c.create_text(lx1 + 10, 94, text=side, fill=RULE, font=(self.font, 9, "bold"), anchor="w")
        ss = self.session
        if ss.rfp_name:
            bits = [ss.rfp_name.upper()]
            if ss.matrix:
                bits.append(f"{len(ss.matrix)} REQS")
            if ss.map_rows:
                bits.append(f"{len(ss.map_rows)} SECTIONS")
            label = "  ·  ".join(bits)
        else:
            label = "— NO TAPE LOADED —"
        room = max(8, (lx2 - lx1 - 20) // 8 - len(side) - 3)
        c.create_text(lx1 + 22 + 8 * len(side), 94, text=clip(label, room), fill=INK,
                      font=(self.font, 10, "bold"), anchor="w")
        # tape-used odometer + LED meter (scaled to Groq's free daily cap)
        self._odometer(od_x, 32, self.tape_shown)   # first: its masks must not cover the captions
        mode = "PLAYBACK" if self.replay else "LIVE"
        mcol = LED_COLOURS["human"] if self.replay else LED_COLOURS["ok"]
        c.create_text(od_x, 20, text="TAPE USED · TOKENS", fill=MUTED, font=(self.font, 8, "bold"), anchor="w")
        c.create_text(w - 236, 20, text=mode, fill=mcol, font=(self.font, 8, "bold"), anchor="e")
        c.create_text(od_x + 6 * 30 + 12, 52, text=f"/ {GROQ_DAILY_CAP:,}", fill=MUTED, font=self.f_bold, anchor="w")
        segs, sx, sw = 30, od_x, (w - 250 - od_x) / 30
        lit = min(segs, round(self.tape_shown / GROQ_DAILY_CAP * segs))
        for i in range(segs):
            col = (LED_COLOURS["ok"] if i < segs * 0.6 else LED_COLOURS["warn"] if i < segs * 0.85
                   else LED_COLOURS["bad"])
            c.create_rectangle(sx + i * sw, 82, sx + (i + 1) * sw - 3, 94, fill=col if i < lit else FAINT, outline="")
        c.create_text(od_x, 106, text="scale: Groq free-tier cap, 200K tokens/day", fill=MUTED,
                      font=(self.font, 8), anchor="w")
        # stage counter
        n = min(self.view, 6)
        c.create_rectangle(w - 210, 26, w - 20, 86, fill=BG, outline=DIM, width=2)
        glow_text(c, w - 115, 56, f"[ {n} / 6 ]", self.f_counter, AMBER, BG, spread=2)
        c.create_text(w - 115, 104, text="▶ RUNNING" if self.busy else "STAGE", fill=AMBER if self.busy else MUTED,
                      font=(self.font, 8, "bold"))

    def _odometer(self, x, y, value):
        """Six mechanical digit wheels, each its own small canvas so a rolling digit is clipped at the window.
        A wheel rolls only while every wheel to its right passes 9 -> 0."""
        dw, dh = 30, 40
        if not hasattr(self, "wheels"):
            self.wheels = [tk.Canvas(self.hdr, width=dw - 4, height=dh, bg=BG, highlightthickness=1,
                                     highlightbackground=DIM) for _ in range(6)]
        v = max(0.0, value)
        f = (self.font, 18, "bold")
        for i, wc in enumerate(self.wheels):        # i = 0 is the rightmost wheel
            p = 10 ** i
            digit = int(v // p) % 10
            roll = (v % 1) if i == 0 else max(0.0, (v % p) - (p - 1))
            wc.delete("all")
            cy = dh / 2 - roll * dh
            wc.create_text((dw - 4) / 2 + 1, cy, text=str(digit), fill=TEXT, font=f)
            wc.create_text((dw - 4) / 2 + 1, cy + dh, text=str((digit + 1) % 10), fill=TEXT, font=f)
            wc.create_line(0, dh / 2, dw, dh / 2, fill="#000000")      # the drum seam
            self.hdr.create_window(x + (5 - i) * dw, y, window=wc, anchor="nw")

    def _body(self):
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)
        # stage rail
        rail = tk.Frame(body, bg=PANEL, width=230)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        tk.Label(rail, text="STAGES", bg=PANEL, fg=MUTED, font=self.f_bold, anchor="w").pack(fill="x", padx=14, pady=(14, 6))
        self.rail_rows = {}
        for s in STAGES:
            row = tk.Frame(rail, bg=PANEL, cursor="hand2")
            row.pack(fill="x", padx=8, pady=2)
            led = tk.Canvas(row, width=28, height=28, bg=PANEL, highlightthickness=0)
            led.pack(side="left", padx=(2, 4), pady=1)
            lab = tk.Label(row, text=f"{s.n:02d} {s.name}", bg=PANEL, fg=OFF, font=self.f_bold, anchor="w")
            lab.pack(side="left", fill="x", expand=True)
            for wdg in (row, led, lab):
                wdg.bind("<Button-1>", lambda e, n=s.n: self.goto(n))
            self.rail_rows[s.n] = (row, led, lab)
        legend = tk.Canvas(rail, height=88, width=210, bg=PANEL, highlightthickness=0)
        legend.pack(side="bottom", pady=8)
        for i, (k, lab) in enumerate((("ok", "READY / PASS"), ("warn", "PARTIAL / FLAG"),
                                      ("bad", "CUSTOM / MISSING"), ("human", "ESCALATE → a person"))):
            x, y = 18, 10 + i * 21
            draw_led(legend, x + 5, y, 4, LED_COLOURS[k], PANEL)
            legend.create_text(x + 18, y, text=lab, fill=MUTED, font=(self.font, 9, "bold"), anchor="w")

        # main panel
        main = tk.Frame(body, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=16, pady=12)
        self.title_lbl = tk.Label(main, bg=BG, fg=AMBER, font=self.f_title, anchor="w")
        self.title_lbl.pack(fill="x")
        self.blurb_lbl = tk.Label(main, bg=BG, fg=MUTED, font=self.f_body, anchor="w", justify="left")
        self.blurb_lbl.pack(fill="x", pady=(0, 8))
        self.tools = tk.Frame(main, bg=BG)
        self.tools.pack(fill="x", pady=(0, 6))

        self.pane = tk.PanedWindow(main, orient="vertical", bg=BG, sashwidth=6, bd=0)
        self.pane.pack(fill="both", expand=True)
        tf = tk.Frame(self.pane, bg=BG)
        self.tree = ttk.Treeview(tf, show="headings", selectmode="browse")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for k, col in LED_COLOURS.items():
            self.tree.tag_configure(k, foreground=col)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_detail())
        self.tree_frame = tf
        xf = tk.Frame(self.pane, bg=BG)
        self.text = tk.Text(xf, bg=BG, fg=TEXT, insertbackground=AMBER, font=self.f_body, wrap="word",
                            relief="flat", highlightthickness=1, highlightbackground=FAINT, highlightcolor=DIM,
                            padx=10, pady=8, selectbackground=FAINT, selectforeground=AMBER)
        tsb = ttk.Scrollbar(xf, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=tsb.set)
        self.text.pack(side="left", fill="both", expand=True)
        tsb.pack(side="right", fill="y")
        self.text_frame = xf

    def _footer(self):
        foot = tk.Frame(self.root, bg=PANEL)
        foot.pack(fill="x", side="bottom")
        gates = tk.Frame(foot, bg=PANEL)
        gates.pack(fill="x", padx=12, pady=(10, 6))
        self.btn = {}
        keys = [("run", "play", "RUN", self.run_stage, AMBER), ("revise", "rew", "REVISE", self.revise, AMBER),
                ("approve", "rec", "APPROVE", self.approve, LED_COLOURS["bad"]),
                ("escalate", "eject", "ESCALATE", self.escalate, LED_COLOURS["human"]),
                (None, None, None, None, None),
                ("edit", "edit", "EDIT", self.edit, AMBER), ("back", "back", "BACK TO DRAFT", self.back_to_draft, AMBER)]
        for key, glyph, word, cmd, accent in keys:
            if key is None:
                tk.Frame(gates, bg=PANEL, width=18).pack(side="left")
                continue
            k = Key(gates, glyph, word, cmd, self.font, accent, width=120 if key == "back" else 92)
            k.pack(side="left", padx=(0, 4))
            self.btn[key] = k
        self.status = tk.Label(gates, bg=PANEL, fg=MUTED, font=self.f_body, anchor="e")
        self.status.pack(side="right")
        self.console = tk.Text(foot, height=5, bg=BG, fg=MUTED, font=(self.font, 10), relief="flat",
                               highlightthickness=0, padx=10, pady=4, state="disabled")
        self.console.pack(fill="x", padx=12, pady=(0, 10))

    def _button(self, parent, label, cmd):
        return tk.Button(parent, text=label, command=cmd, bg=PANEL, fg=AMBER, activebackground=AMBER,
                         activeforeground=BG, disabledforeground=OFF, font=self.f_bold, relief="flat", bd=0,
                         highlightthickness=1, highlightbackground=DIM, padx=14, pady=6, cursor="hand2")

    # ------------------------------------------------------------ helpers

    def log(self, msg: str):
        self.console.configure(state="normal")
        self.console.insert("end", "› " + msg + "\n")
        self.console.see("end")
        self.console.configure(state="disabled")

    def set_text(self, s: str, editable: bool = False):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", s)
        self.text.configure(state="normal" if editable else "disabled")

    def table(self, cols: list[tuple[str, str, int]], rows: list[tuple], tags: list[str]):
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = [c[0] for c in cols]
        for cid, head, width in cols:
            self.tree.heading(cid, text=head, anchor="w")
            self.tree.column(cid, width=width, minwidth=30, stretch=width > 200, anchor="w")
        for i, (vals, tag) in enumerate(zip(rows, tags)):
            self.tree.insert("", "end", iid=str(i), values=vals, tags=(tag,))

    def layout(self, mode: str):
        """mode: 'table' (rows + detail below) or 'text' (text only)."""
        for p in self.pane.panes():
            self.pane.forget(p)
        if mode == "table":
            self.pane.add(self.tree_frame, stretch="always", minsize=160)
            self.pane.add(self.text_frame, stretch="never", minsize=90, height=170)
        else:
            self.pane.add(self.text_frame, stretch="always")

    def tools_for(self, buttons: list[tuple[str, callable]]):
        for wdg in self.tools.winfo_children():
            wdg.destroy()
        if buttons:
            self.tools.pack(fill="x", pady=(0, 6), before=self.pane)
        else:
            self.tools.pack_forget()
        for label, cmd in buttons:
            self._button(self.tools, label, cmd).pack(side="left", padx=(0, 8))

    # ------------------------------------------------------------ rendering

    def render(self):
        s = STAGES[self.view - 1]
        self.title_lbl.configure(text=f"STAGE {s.n:02d} // {s.title.upper()}")
        self.blurb_lbl.configure(text=s.blurb)
        getattr(self, f"_render_{s.n}")()
        self._refresh_rail()
        self._refresh_buttons()
        self._draw_header()

    def _render_1(self):
        self.layout("text")
        self.tools_for([("LOAD RFP FILE…", self.ask_rfp)])
        ss = self.session
        if ss.rfp_text:
            self.blurb_lbl.configure(text=f"{ss.rfp_name}  ·  {len(ss.rfp_text):,} characters extracted. "
                                          "Check the text is complete, then APPROVE.")
            self.set_text(ss.rfp_text)
        else:
            self.set_text("No RFP loaded.\n\nFile > Open RFP… (.txt, .pdf, .docx). Scanned PDFs are not supported.")

    def _render_2(self):
        self.layout("table")
        self.tools_for([])
        rows = self.session.matrix
        risk = [risk_flag(r) for r in rows]
        self.table([("risk", "⚠", 34), ("id", "#", 50), ("req", "REQUIREMENT", 640), ("type", "TYPE", 100),
                    ("src", "RFP SOURCE", 220)],
                   [("⚠" if m else "", r["id"], clip(r.get("requirement"), 130), r.get("type", ""),
                     clip(r.get("source"), 50)) for r, m in zip(rows, risk)],
                   ["bad" if m else "warn" for m in risk])
        self.set_text(f"{len(rows)} requirements, {sum(risk)} marked ⚠ (missing one could disqualify the bid). "
                      "Select a row for detail. EDIT to fix the list by hand, REVISE to re-run."
                      if rows else "Not run yet. Press ▶ RUN.")

    def _render_3(self):
        self.layout("table")
        self.tools_for([])
        rows = self.session.map_rows
        tags = [LED.get(str(r.get("status", "")).upper(), "bad") for r in rows]
        self.table([("led", "", 34), ("sec", "REQUIRED SECTION", 300), ("st", "STATUS", 100),
                    ("blk", "LIBRARY BLOCKS", 380), ("gap", "GAPS", 60)],
                   [("●", clip(r.get("required_section"), 60), r.get("status", "?"),
                     clip(", ".join(r.get("library_blocks") or []) or "—", 90), len(r.get("gaps") or []))
                    for r in rows], tags)
        self.set_text(self._counts(rows) + "\nSelect a row for detail." if rows else "Not run yet. Press ▶ RUN.")

    def _render_4(self):
        self.layout("text")
        self.tools_for([("LOAD DRAFT FILE…", self.ask_draft)])
        self.set_text(self.session.draft or "", editable=True)
        if not self.session.draft:
            self.blurb_lbl.configure(text=STAGES[3].blurb + "  ▶ RUN to build it from the approved map, "
                                          "or paste / load a draft. Then APPROVE.")

    def _render_5(self):
        self.layout("table")
        self.tools_for([])
        self.session.refresh_forms()  # the draft may have been edited by hand since Stage 4
        rows = self.session.forms
        self.table([("led", "", 34), ("item", "ITEM FOR A PERSON", 500), ("why", "WHY", 400), ("src", "FROM", 100)],
                   [("●", clip(r["item"], 90), clip(r["why"], 80), r.get("source", "")) for r in rows],
                   [LED.get(r["status"], "warn") for r in rows])
        n_esc = sum(1 for r in rows if r["status"] == "ESCALATE")
        self.set_text(f"{len(rows)} items for a person ({n_esc} ESCALATE). Built locally from the map, the draft "
                      "and the RFP's requirements; no model call. Pricing, signatures and submission are never "
                      "automated." if rows else "Nothing yet: run and approve Stage 3 first.")

    def _render_6(self):
        self.layout("table")
        self.tools_for([])
        rows = self.session.check
        req = {r["id"]: r.get("requirement", "") for r in self.session.matrix}
        tags = [LED.get(str(r.get("status", "")).upper(), "bad") for r in rows]
        self.table([("led", "", 34), ("id", "#", 50), ("st", "STATUS", 100), ("req", "REQUIREMENT", 380),
                    ("ev", "EVIDENCE (QUOTE FROM DRAFT)", 420)],
                   [("●", r.get("id"), r.get("status", "?"), clip(req.get(r.get("id"), ""), 70),
                     clip(r.get("evidence") or "—", 80)) for r in rows], tags)
        if rows:
            self.set_text(self._counts(rows) + "\nFLAG / MISSING → ◀ BACK TO DRAFT.  ESCALATE rows go to a person.  "
                          "APPROVE hands the proposal to human sign-off.")
        else:
            self.set_text("Not run yet. Needs an approved matrix (Stage 2) and draft (Stage 4). Press ▶ RUN.")

    @staticmethod
    def _counts(rows):
        c = {}
        for r in rows:
            k = str(r.get("status", "?")).upper()
            c[k] = c.get(k, 0) + 1
        return "  ·  ".join(f"{k} {v}" for k, v in c.items())

    def show_detail(self):
        sel = self.tree.selection()
        if not sel:
            return
        i = int(sel[0])
        v = self.view
        if v == 2:
            r = self.session.matrix[i]
            out = (f"{'⚠ ' if risk_flag(r) else ''}{r['id']}  {r.get('requirement', '')}\n\n"
                   f"Source: {r.get('source', '—')}" + (f"\nType: {r['type']}" if r.get("type") else "")
                   + ("\nDisqualification risk: missing this could get the proposal rejected." if risk_flag(r) else "")
                   + ("\n(Marked mandatory by Stage 2; ⚠ hidden because it reads as a contract term after award.)"
                      if is_mandatory(r) and not risk_flag(r) else ""))
        elif v == 3:
            r = self.session.map_rows[i]
            gaps = "\n".join(f"  • {g}" for g in r.get("gaps") or []) or "  none"
            out = (f"{r.get('required_section')}  [{r.get('status')}]\n\nRequires: {r.get('what_it_requires', '')}\n"
                   f"Library blocks: {', '.join(r.get('library_blocks') or []) or '—'}\n"
                   f"Custom work: {r.get('custom_work_needed', '')}\nGaps:\n{gaps}")
        elif v == 5:
            r = self.session.forms[i]
            out = f"[{r['status']}]  from {r.get('source', '?')}\n\n{r['item']}\n\n{r['why']}"
        elif v == 6:
            r = self.session.check[i]
            req = {x["id"]: x.get("requirement", "") for x in self.session.matrix}.get(r.get("id"), "")
            miss = ", ".join(r.get("missing_elements") or []) or "—"
            out = (f"{r.get('id')}  [{r.get('status')}]  {req}\n\nEvidence: “{r.get('evidence') or ''}”\n"
                   f"Missing: {miss}\nFix: {r.get('fix', '')}\n{r.get('note') or ''}")
        else:
            return
        self.set_text(out)

    def _refresh_rail(self):
        for n, (row, led, lab) in self.rail_rows.items():
            state = self.session.approved.get(n)
            if state:
                col = LED_COLOURS[STAGE_LED[state]]
            elif n == self.unlocked and n <= 6:
                col = AMBER if self.blink or not self.busy else FAINT
            else:
                col = FAINT
            bg = FAINT if n == self.view else PANEL
            led.delete("all")
            led.configure(bg=bg)
            lit = col != FAINT
            draw_led(led, 14, 14, 6, col if lit else AMBER, bg, on=lit)
            fg = AMBER if n <= self.unlocked else OFF
            for wdg in (row, lab):
                wdg.configure(bg=bg)
            lab.configure(fg=fg)

    def _refresh_buttons(self):
        v, ss, idle = self.view, self.session, not self.busy
        model = STAGES[v - 1].app is not None
        has = {1: bool(ss.rfp_text), 2: bool(ss.matrix), 3: bool(ss.map_rows), 4: bool(ss.draft), 5: True,
               6: bool(ss.check)}[v]
        ready = {2: bool(ss.rfp_text), 3: bool(ss.rfp_text), 4: bool(ss.map_rows), 6: bool(ss.matrix and ss.draft)}
        can_run = model and idle and ready.get(v, False)
        pending4 = v == 4 and any(needs_model(r) and i not in ss.drafted for i, r in enumerate(ss.map_rows))
        self._en("run", can_run and (not has or pending4) or (self.busy and self.held_key == "run"))
        self._en("revise", can_run and has or (self.busy and self.held_key == "revise"))
        self._en("approve", idle and has and v <= self.unlocked)
        self._en("edit", idle and v in (2, 3) and has)
        self._en("escalate", idle and v <= self.unlocked)
        self._en("back", idle and v == 6 and has)
        mode = "REPLAY" if self.replay else "LIVE"
        self.status.configure(text=f"{mode}  ·  {ss.rfp_name or 'no RFP'}" + ("  ·  working…" if self.busy else ""))

    def _en(self, key, on):
        self.btn[key].set_state(on, held=self.busy and self.held_key == key)

    # ------------------------------------------------------------ actions

    def goto(self, n: int):
        if n <= self.unlocked:
            self._grab_draft()
            self.view = n
            self.render()

    def _grab_draft(self):
        if self.view == 4:
            self.session.draft = self.text.get("1.0", "end").strip()

    def ask_rfp(self):
        p = filedialog.askopenfilename(title="Open RFP", filetypes=[("RFP", "*.pdf *.docx *.txt *.md"), ("All", "*")])
        if p:
            self.load_rfp(Path(p))

    def load_rfp(self, path: Path):
        try:
            text = read_document(path)
        except Exception as e:
            messagebox.showerror("Could not read RFP", str(e))
            return
        if self.replay:
            self.new_session(quiet=True)
        self.session.rfp_name, self.session.rfp_text = path.name, text
        self.session.record(1, "input", file=path.name, chars=len(text))
        self.log(f"Loaded {path.name}: {len(text):,} characters.")
        self.view = 1
        self.render()

    def ask_draft(self):
        p = filedialog.askopenfilename(title="Open draft", filetypes=[("Draft", "*.docx *.txt *.md"), ("All", "*")])
        if p:
            try:
                self.session.draft = read_document(Path(p))
            except Exception as e:
                messagebox.showerror("Could not read draft", str(e))
                return
            self.session.record(4, "input", file=Path(p).name, chars=len(self.session.draft))
            self.log(f"Loaded draft {Path(p).name}.")
            if self.unlocked >= 4:
                self.view = 4
            self.render()

    def ask_export(self):
        """Write the .xlsx tracker and .docx draft for whatever the session holds so far (live or replay)."""
        self._grab_draft()  # keep hand edits made in the draft view
        ss = self.session
        if not (ss.matrix or ss.map_rows or ss.draft):
            messagebox.showinfo("Nothing to export", "Run at least Stage 2 first.")
            return
        d = filedialog.askdirectory(title="Export to folder", initialdir=str(Path.home()))
        if not d:
            return
        src = self.replay.path.name if self.replay else (ss.log_path.name if ss.log_path else "")
        try:
            from .export import export_session
            files = export_session(ss, Path(d), source=src)
        except Exception as e:  # noqa: BLE001  (show any failure; never crash the GUI)
            messagebox.showerror("Export failed", str(e))
            return
        self.log("EXPORTED " + " and ".join(str(f) for f in files))

    def ask_replay(self):
        runs = user_dir() / "runs"
        start = runs if runs.exists() and any(runs.glob("*.json")) else demo_dir()
        p = filedialog.askopenfilename(title="Replay run log (demo takes ship with the app)", initialdir=str(start),
                                       filetypes=[("Run log", "*.json")])
        if p:
            self.open_replay(Path(p))

    def open_replay(self, path: Path):
        try:
            self.replay = Replay(path)
        except Exception as e:
            messagebox.showerror("Not a run log", str(e))
            return
        self.session = self.replay.session()
        self.view = self.unlocked = 1
        self.tape_shown = 0.0
        stages = sorted({e["stage"] for e in self.replay.log["events"] if e["kind"] == "result"})
        self.log(f"REPLAY {path.name}: recorded results for stages {stages}. No network calls, no tokens.")
        self.render()

    def new_session(self, quiet=False):
        self.replay = None
        self.session = Session()
        self.view = self.unlocked = 1
        self.tape_shown = 0.0
        if not quiet:
            self.log("New live session.")
        self.render()

    def run_stage(self, revise=False):
        if self.busy:
            return
        n = self.view
        self._grab_draft()
        self.busy = True
        self.held_key = "revise" if revise else "run"
        self.log(f"Stage {n} {'re-running' if revise else 'running'}" + (" (replay)" if self.replay else " on Dify…"))
        self.render()

        def work():
            try:
                self.q.put(("ok", n, call_stage(n, self.session, self.cfg, self.replay, revise=revise,
                                                progress=lambda m: self.q.put(("log", n, m)))))
            except Exception as e:  # noqa: BLE001 - show any failure in the console
                self.q.put(("err", n, e))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, n, payload = self.q.get_nowait()
                if kind == "log":  # progress from a multi-call stage (4, 6); still working
                    self.log(f"Stage {n}: {payload}")
                    continue
                self.busy = False
                self.held_key = None
                if kind == "ok":
                    self.session.apply(n, payload["outputs"])
                    self.session.record(n, "result", outputs=payload["outputs"], elapsed=payload["elapsed"],
                                        tokens=payload["tokens"], replayed=payload["replayed"])
                    secs = f"{payload['elapsed']:.0f}s" if payload.get("elapsed") else "?s"
                    self.log(f"Stage {n} done: {secs}, {payload.get('tokens') or '?'} tokens"
                             + (" (recorded)" if payload["replayed"] else ""))
                else:
                    msg = str(payload)
                    hint = "  Free-tier quota? Try replay mode." if "429" in msg or "limit" in msg.lower() else ""
                    self.log(f"Stage {n} FAILED: {clip(msg, 220)}{hint}")
                self.render()
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def revise(self):
        self.session.record(self.view, "decision", decision="REVISE")
        self.run_stage(revise=True)

    def approve(self):
        n = self.view
        self._grab_draft()
        if n == 4 and not self.session.draft:
            messagebox.showwarning("No draft", "Paste or load a draft first.")
            return
        self.session.approved[n] = "APPROVE"
        self.session.record(n, "decision", decision="APPROVE")
        self.log(f"Stage {n} approved.")
        if n == 6:
            esc = sum(1 for r in self.session.check if str(r.get("status")).upper() == "ESCALATE")
            messagebox.showinfo("Ready for human sign-off",
                                f"Compliance check approved. {esc} item(s) are escalated to a person "
                                "(pricing, signatures, forms, submission). Nothing is submitted automatically.")
            self.render()
            return
        self.unlocked = max(self.unlocked, n + 1)
        self.view = n + 1
        self.render()

    def escalate(self):
        n = self.view
        self.session.approved[n] = "ESCALATE"
        self.session.record(n, "decision", decision="ESCALATE")
        self.log(f"Stage {n} escalated to a person. Pipeline paused here; APPROVE once it is resolved.")
        self.render()

    def back_to_draft(self):
        fixes = [f"{r.get('id')} [{r.get('status')}]: {r.get('fix')}" for r in self.session.check
                 if str(r.get("status")).upper() in ("FLAG", "MISSING")]
        self.session.record(6, "decision", decision="BACK_TO_DRAFT", fixes=fixes)
        self.session.fixes = fixes  # sent to Stage 4 as reviewer notes on the next RUN / REVISE
        for k in (4, 6):
            self.session.approved.pop(k, None)
        self.session.check = []
        self.unlocked = 4
        self.view = 4
        self.log("Back to draft. Fix list:")
        for f in fixes:
            self.log("   " + clip(f, 160))
        self.render()

    def edit(self):
        n = self.view
        rows = self.session.matrix if n == 2 else self.session.map_rows
        win = tk.Toplevel(self.root, bg=BG)
        win.title(f"EDIT stage {n} rows (JSON)")
        win.geometry("900x600")
        txt = tk.Text(win, bg=BG, fg=TEXT, insertbackground=AMBER, font=self.f_body, relief="flat", padx=10, pady=8)
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        txt.insert("1.0", json.dumps(rows, indent=2))

        def save():
            try:
                new = json.loads(txt.get("1.0", "end"))
                assert isinstance(new, list)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Not valid", f"Needs a JSON list of rows.\n{e}", parent=win)
                return
            if n == 2:
                self.session.matrix = new
            else:
                self.session.map_rows = new
                self.session.refresh_forms()
            self.session.record(n, "decision", decision="EDIT", rows=new)
            self.log(f"Stage {n} edited by hand ({len(new)} rows).")
            win.destroy()
            self.render()

        self._button(win, "SAVE", save).pack(pady=(0, 10))

    SETTINGS_FIELDS = [("base_url", "Dify API base URL", "https://api.dify.ai/v1"),
                       ("stage2_key", "Stage 2 app key (matrix)", "app-..."),
                       ("stage3_key", "Stage 3 app key (map)", "app-..."),
                       ("stage4_key", "Stage 4 app key (draft)", "app-..."),
                       ("stage6_key", "Stage 6 app key (check)", "app-...")]

    def settings(self):
        """Paste the Dify link and app keys; saved to basilisk.ini in the user folder (never in the app)."""
        win = tk.Toplevel(self.root, bg=BG)
        win.title("SETTINGS")
        win.transient(self.root)
        tk.Label(win, text="Live runs need a Dify link and one key per stage. Replay needs none of this.",
                 bg=BG, fg=TEXT, font=self.f_body).grid(row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 8))
        entries: dict[str, tk.Entry] = {}
        for i, (k, label, hint) in enumerate(self.SETTINGS_FIELDS, 1):
            tk.Label(win, text=label, bg=BG, fg=TEXT, font=self.f_bold).grid(row=i, column=0, sticky="w", padx=12, pady=4)
            e = tk.Entry(win, width=52, bg=PANEL, fg=TEXT, insertbackground=AMBER, font=self.f_body, relief="flat",
                         show="" if k == "base_url" else "\u2022")
            e.insert(0, self.cfg.get(INI_KEYS[k], ""))
            e.grid(row=i, column=1, sticky="we", padx=(0, 6), pady=4)
            tk.Label(win, text=hint, bg=BG, fg=TEXT, font=self.f_body).grid(row=i, column=2, sticky="w", padx=(0, 12))
            entries[k] = e
        show = tk.BooleanVar(value=False)

        def toggle():
            for k, e in entries.items():
                if k != "base_url":
                    e.config(show="" if show.get() else "\u2022")
        tk.Checkbutton(win, text="Show keys", variable=show, command=toggle, bg=BG, fg=TEXT, selectcolor=PANEL,
                       activebackground=BG, activeforeground=AMBER, font=self.f_body
                       ).grid(row=len(entries) + 1, column=1, sticky="w")

        def save():
            ini = save_ini({k: e.get() for k, e in entries.items()})
            self.cfg = load_config()
            miss = missing_keys(self.cfg)
            self.log(f"Settings saved to {ini}." + (f" Still missing: {', '.join(miss)}" if miss else " Live mode ready."))
            win.destroy()
            self.render()

        row = len(entries) + 2
        tk.Label(win, text=f"Saved to: {user_dir() / 'basilisk.ini'}", bg=BG, fg=TEXT, font=self.f_body
                 ).grid(row=row, column=0, columnspan=3, sticky="w", padx=12, pady=(8, 0))
        self._button(win, "SAVE", save).grid(row=row + 1, column=0, columnspan=3, pady=12)

    # ------------------------------------------------------------ boot

    def _boot_lines(self) -> list[tuple[str, str]]:
        """Real checks only (nothing here touches the network). (text, colour group)."""
        def row(label, value, ok=True):
            return (f"{label} {'.' * max(3, 34 - len(label))} {value}", "ok" if ok else "bad")
        pack = firm_pack(self.cfg)
        blocks = [f for f in pack.rglob("*") if f.is_file() and f.suffix in (".md", ".yaml")
                  and f.name not in ("README.md", "PROVENANCE.md")] if pack.exists() else []
        home = str(Path.home())
        runs = str(user_dir() / "runs").replace(home, "~")
        lines = [(f"PROJECT COBALT BASILISK  ·  RFP RESPONSE DECK  v{VERSION} (BETA)", "title"),
                 ("GROUP 6 · ISTM 6227 · MIT LICENSE", "dim"), ("", "dim"),
                 row("PYTHON / TK", f"{platform.python_version()} / {tk.TkVersion}"),
                 row("FIRM PACK: MERIDIAN", f"{len(blocks)} BLOCKS ON DISK" if blocks else "NOT ON DISK (LIVES IN DIFY)"),
                 row("DIFY LINK", "CONFIGURED" if self.cfg.get("DIFY_BASE_URL") else "NOT CONFIGURED",
                     bool(self.cfg.get("DIFY_BASE_URL")))]
        for n, name in ((2, "MATRIX"), (3, "MAP"), (4, "DRAFT"), (6, "CHECK")):
            env = f"DIFY_{STAGES[n - 1].app}_KEY"
            lines.append(row(f"STAGE {n} {name} KEY", "FOUND" if self.cfg.get(env) else "NOT FOUND", bool(self.cfg.get(env))))
        lines += [row("RUN LOG", runs),
                  row("MODE", "PLAYBACK (NO NETWORK, NO TOKENS)" if self.replay else "LIVE"), ("", "dim"),
                  ("READY.", "title")]
        return lines

    def boot_sequence(self):
        ov = tk.Frame(self.root, bg=BG)
        ov.place(relx=0, rely=0, relwidth=1, relheight=1)
        txt = tk.Text(ov, bg=BG, fg=TEXT, font=(self.font, 13), relief="flat", highlightthickness=0,
                      padx=60, pady=50, cursor="arrow")
        txt.pack(fill="both", expand=True)
        cols = {"title": AMBER, "dim": MUTED, "ok": TEXT, "bad": LED_COLOURS["bad"]}
        for k, col in cols.items():
            txt.tag_configure(k, foreground=col)
        txt.tag_configure("title", font=(self.font, 13, "bold"))
        lines = self._boot_lines()
        state = {"i": 0, "done": False}

        def finish(_e=None):
            if state["done"]:
                return
            state["done"] = True
            self.root.unbind_all("<Key>")
            ov.destroy()
            bad = [ln for ln, k in lines if k == "bad"]
            self.log("Boot check: " + ("all keys found." if not bad else f"{len(bad)} problem(s): "
                                       + "; ".join(" ".join(b.split()) for b in bad)))

        def step():
            if state["done"]:
                return
            txt.configure(state="normal")
            if txt.tag_ranges("cursor"):
                txt.delete("cursor.first", "cursor.last")
            if state["i"] < len(lines):
                ln, k = lines[state["i"]]
                txt.insert("end", ln + "\n", k)
                state["i"] += 1
                txt.insert("end", "█", "cursor")
                txt.configure(state="disabled")
                self.root.after(150, step)
            else:
                txt.insert("end", "\nPRESS ANY KEY", "dim")
                txt.configure(state="disabled")
                self.root.after(1400, finish)

        txt.tag_configure("cursor", foreground=AMBER)
        self.root.bind_all("<Key>", finish)
        ov.bind("<Button-1>", finish)
        txt.bind("<Button-1>", finish)
        step()

    # ------------------------------------------------------------ animation

    def _animate(self):
        redraw = False
        target = float(self.tape_total)
        if self.tape_shown != target:
            diff = target - self.tape_shown
            if self.calm.get() or abs(diff) <= 1.0:
                self.tape_shown = target
            else:  # ease toward the new total (~1.5 s), never stepping past it (overshoot made it twitch forever)
                step = diff * 0.15 + (1.0 if diff > 0 else -1.0)
                self.tape_shown = target if abs(step) >= abs(diff) else self.tape_shown + step
            redraw = True
        if self.busy and not self.calm.get():
            self.angle += 0.25
            redraw = True
        if redraw:
            self._draw_header()
        self.root.after(40, self._animate)

    def _blink(self):
        self.blink = not self.blink
        if self.busy:
            self._refresh_rail()
        self.root.after(500, self._blink)


def selftest() -> dict:
    """What a packaged build can see, without opening a window (used by the release workflow)."""
    from .export import export_session
    from .pipeline import app_root
    pack = firm_pack(load_config())
    demos = sorted(p.name for p in demo_dir().glob("*.json"))
    report = {"version": VERSION, "frozen": bool(getattr(sys, "frozen", False)), "app_root": str(app_root()),
              "pack_files": sum(1 for f in pack.rglob("*") if f.is_file()) if pack.exists() else 0,
              "demos": len(demos), "tk": tk.TkVersion}
    if demos:  # one full export from a bundled take proves openpyxl + python-docx made it into the bundle
        import tempfile
        log = json.loads((demo_dir() / demos[0]).read_text())
        s = Session(rfp_name=log.get("rfp_name", ""), draft=log.get("draft", ""), mode="replay")
        for ev in log.get("events", []):
            if ev.get("kind") == "result":
                s.apply(ev["stage"], ev["outputs"])
        with tempfile.TemporaryDirectory() as d:
            report["export"] = [p.name for p in export_session(s, Path(d))]
    report["ok"] = report["pack_files"] > 0 and report["demos"] > 0 and len(report.get("export", [])) == 2
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cobalt Basilisk RFP response deck")
    ap.add_argument("--replay", help="replay a saved run log (no network)")
    ap.add_argument("--rfp", help="preload an RFP file")
    ap.add_argument("--calm", action="store_true", help="reduced motion: no boot sequence, reels or rolling counter")
    ap.add_argument("--selftest", metavar="OUT", help=argparse.SUPPRESS)  # packaging check: write a report, exit
    a = ap.parse_args(argv)
    if a.selftest:
        Path(a.selftest).write_text(json.dumps(selftest(), indent=2))
        return
    root = tk.Tk()
    Deck(root, replay_path=a.replay, rfp_path=a.rfp, calm=a.calm)
    root.mainloop()


if __name__ == "__main__":
    main()
