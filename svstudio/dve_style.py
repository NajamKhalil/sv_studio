"""Shared DVE-style Tk theme, icons and small widget helpers.

This module only provides native Tk chrome (classic gray panels, compact fonts
and small pixel icons).  It contains no simulation or waveform semantics and no
browser/HTML dependency.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

DVE_BG = "#d4d0c8"
DVE_LIGHT = "#f0f0f0"
DVE_DARK = "#808080"
DVE_TEXT = "#000000"
WAVE_BG = "#000000"
TRACE_GREEN = "#00e060"
TRACE_CYAN = "#00d0ff"
TRACE_RED = "#ff3030"
TRACE_GRAY = "#606060"
BUS_FILL = "#404040"
PANEL_BG = "#ffffff"
MATCH_BG = "#ffe600"

DVE_FONT = ("Tahoma", 8)
DVE_FONT_BOLD = ("Tahoma", 8, "bold")
DVE_MONO = ("Consolas", 9)

# 13x13 pixel-art bitmaps: G=green, R=red, B=blue, Y=yellow, W=white,
# C=cyan, K=black, g=gray, .=transparent.
_PALETTE = {
    "G": "#00a000", "R": "#d02020", "B": "#2050d0", "Y": "#e8c020",
    "W": "#ffffff", "C": "#00b0d0", "K": "#101010", "g": "#707070",
    "b": "#a0c8ff", "y": "#ffe080", "d": "#304060",
}

_ICONS = {
    "play": (
        ".............",
        "......G......",
        "......GG.....",
        "......GGG....",
        "......GGGG...",
        "......GGGGG..",
        "......GGGGGG.",
        "......GGGGG..",
        "......GGGG...",
        "......GGG....",
        "......GG.....",
        "......G......",
        ".............",
    ),
    "stop": (
        ".............",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        "..RRRRRRRRR..",
        ".............",
        ".............",
    ),
    "pause": (
        ".............",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        "..BB...BB....",
        ".............",
    ),
    "step": (
        ".............",
        ".....B.......",
        ".....BB......",
        ".....BBB.....",
        ".....BBBB....",
        ".....BBBBB...",
        ".....BBBBBB..",
        ".....BBBBB...",
        ".....BBBB....",
        ".....BBB.....",
        ".....BB......",
        ".....B.......",
        ".............",
    ),
    "step_source": (
        ".............",
        "....BBBBB....",
        "....B...B....",
        "....B...B....",
        "....BBBBB....",
        ".....BB......",
        "....BBBB.....",
        ".....BB......",
        "....B..B.....",
        "...B....B....",
        "..B......B...",
        ".............",
        ".............",
    ),
    "restart": (
        ".............",
        "....BBBB.....",
        "..BB....BB...",
        ".BB......BB..",
        ".BB.....B.B..",
        ".BB..B......B",
        ".BB..BB.....B",
        ".BB..........",
        "..BB.......B.",
        "...BB.....BB.",
        "....BBBBBB...",
        ".............",
        ".............",
    ),
    "open": (
        ".............",
        "..yyyy.......",
        ".yYYYYyy.....",
        ".yYYYYYYy....",
        ".yYYYYYYYYYY.",
        ".yYYYYYYYYYY.",
        ".yYYYYYYYYYY.",
        ".yYYYYYYYYYY.",
        ".yYYYYYYYYYY.",
        ".yyyyyyyyyyy.",
        ".............",
        ".............",
        ".............",
    ),
    "save": (
        ".............",
        "..BBBBBBBBB..",
        "..BWWWWWWWB..",
        "..BWWBBBBWB..",
        "..BWWBBBBWB..",
        "..BWWWWWWWB..",
        "..BBBBBBBBB..",
        "..BWWWWWWWB..",
        "..BWWBBBBWB..",
        "..BWWBBBBWB..",
        "..BWWWWWWWB..",
        "..BBBBBBBBB..",
        ".............",
    ),
    "search": (
        ".............",
        "....WWW......",
        "...WCCCW.....",
        "...WCCCW.....",
        "...WCCCW.....",
        "....WWW......",
        ".....WW......",
        "......WW.....",
        ".......WW....",
        "........WW...",
        ".........WW..",
        "..........WW.",
        ".............",
    ),
    "zoom_in": (
        ".............",
        "....WWW......",
        "...WCCCW.....",
        "...WCBCW.....",
        "...WCCCW.....",
        "....WWW......",
        ".....WW......",
        "......WW.....",
        ".......WW....",
        "........WW...",
        ".........WW..",
        "..........WW.",
        ".............",
    ),
    "zoom_out": (
        ".............",
        "....WWW......",
        "...WCCCW.....",
        "...WCCCW.....",
        "...WCCCW.....",
        "....WWW......",
        ".....WW......",
        "......WW.....",
        ".......WW....",
        "........WW...",
        ".........WW..",
        "..........WW.",
        ".............",
    ),
    "zoom_full": (
        ".............",
        ".WW.......WW.",
        ".W.........W.",
        ".W.........W.",
        ".............",
        ".............",
        "....WWWWW....",
        ".............",
        ".............",
        ".W.........W.",
        ".W.........W.",
        ".WW.......WW.",
        ".............",
    ),
    "wave": (
        ".............",
        ".............",
        "..G...G......",
        "..G...G..G...",
        "..G...G..G...",
        "..GGGGG..G...",
        "..G...G..G...",
        "..G...G..G...",
        "..G...G..G...",
        "..G...G..GGG.",
        ".............",
        ".............",
        ".............",
    ),
    "schematic": (
        ".............",
        ".CCCC...CCCC.",
        ".C..C...C..C.",
        ".C..C...C..C.",
        ".CCCC...CCCC.",
        "....C...C....",
        "....CCCCC....",
        ".............",
        ".............",
        ".............",
        ".............",
        ".............",
        ".............",
    ),
    "assertion": (
        ".............",
        "...GGGGGGG...",
        "..GG.....GG..",
        "..G..RRR..G..",
        "..G.R...R.G..",
        "..G..RRR..G..",
        "..G.......G..",
        "...GGGGGGG...",
        ".............",
        ".............",
        ".............",
        ".............",
        ".............",
    ),
    "list": (
        ".............",
        "..KK.KKKKKK..",
        "..KK.KKKKKK..",
        ".............",
        "..KK.KKKKKK..",
        "..KK.KKKKKK..",
        ".............",
        "..KK.KKKKKK..",
        "..KK.KKKKKK..",
        ".............",
        "..KK.KKKKKK..",
        "..KK.KKKKKK..",
        ".............",
    ),
    "watch": (
        ".............",
        ".............",
        "....CCCCC....",
        "..CC.....CC..",
        ".C...KKK...C.",
        ".C..KKKKK..C.",
        ".C...KKK...C.",
        "..CC.....CC..",
        "....CCCCC....",
        ".............",
        ".............",
        ".............",
        ".............",
    ),
    "marker": (
        ".............",
        "..B..........",
        "..BBBBBBBBB..",
        "..BBBBBBBB...",
        "..BBBBBBB....",
        "..BBBBBB.....",
        "..BBBBB......",
        "..B..........",
        "..B..........",
        "..B..........",
        "..B..........",
        "..B..........",
        ".............",
    ),
    "memory": (
        ".............",
        ".BBBBBBBBBBB.",
        ".B...B...B.B.",
        ".B...B...B.B.",
        ".BBBBBBBBBBB.",
        ".B...B...B.B.",
        ".B...B...B.B.",
        ".BBBBBBBBBBB.",
        ".B...B...B.B.",
        ".B...B...B.B.",
        ".BBBBBBBBBBB.",
        ".............",
        ".............",
    ),
    "thread": (
        ".............",
        "..GGG...GGG..",
        ".G...G.G...G.",
        ".G...G.G...G.",
        "..GGG...GGG..",
        ".............",
        "....GGGGG....",
        "...G.....G...",
        "..G..GGG..G..",
        "..G..G.G..G..",
        "...G.....G...",
        "....GGGGG....",
        ".............",
    ),
    "object": (
        ".............",
        "....BBBBB....",
        "...B.....B...",
        "..B..BBB..B..",
        "..B..B.B..B..",
        "..B..BBB..B..",
        "...B.....B...",
        "....BBBBB....",
        ".............",
        "..YYYYYYYYY..",
        "..Y.......Y..",
        "..YYYYYYYYY..",
        ".............",
    ),
    "force": (
        ".............",
        ".......YY....",
        "......YY.....",
        ".....YY......",
        "....YYYYYY...",
        "......YY.....",
        ".....YY......",
        "....YY.......",
        "...YY........",
        ".............",
        ".............",
        ".............",
        ".............",
    ),
    "clock": (
        ".............",
        "....WWWWW....",
        "...W.....W...",
        "..W...W...W..",
        "..W...W...W..",
        "..W...WWW.W..",
        "..W.......W..",
        "..W.......W..",
        "...W.....W...",
        "....WWWWW....",
        ".............",
        ".............",
        ".............",
    ),
}


def configure_dve_style(root) -> ttk.Style:
    """Apply the classic compact DVE-like look to native Tk/ttk widgets."""
    root.configure(bg=DVE_BG)
    root.option_add("*Font", DVE_FONT)
    root.option_add("*Menu.font", DVE_FONT)
    root.option_add("*Menu.tearOff", 0)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=DVE_BG, foreground=DVE_TEXT, font=DVE_FONT)
    style.configure("TFrame", background=DVE_BG)
    style.configure("Panel.TFrame", background=DVE_BG, relief="raised", borderwidth=1)
    style.configure("Bar.TFrame", background=DVE_BG)
    style.configure("TLabel", background=DVE_BG, foreground=DVE_TEXT, font=DVE_FONT)
    style.configure("Header.TLabel", background=DVE_BG, foreground=DVE_TEXT,
                    font=DVE_FONT_BOLD)
    style.configure("Status.TLabel", background=DVE_BG, foreground=DVE_TEXT,
                    font=DVE_FONT, relief="sunken", padding=(4, 1))
    style.configure("TButton", background=DVE_BG, font=DVE_FONT, padding=(4, 1))
    style.map("TButton", background=[("active", "#e8e8e4")])
    style.configure("Pane.TNotebook", background=DVE_BG, borderwidth=1, tabmargins=(2, 2, 2, 0))
    style.configure("TNotebook.Tab", padding=(6, 2), font=DVE_FONT)
    style.map("TNotebook.Tab",
              background=[("selected", DVE_LIGHT), ("!selected", DVE_BG)])
    style.configure("Treeview", background=PANEL_BG, fieldbackground=PANEL_BG,
                    foreground=DVE_TEXT, font=DVE_FONT, rowheight=17,
                    borderwidth=1, relief="sunken")
    style.configure("Treeview.Heading", background=DVE_BG, foreground=DVE_TEXT,
                    font=DVE_FONT_BOLD, padding=(2, 1), relief="raised")
    style.map("Treeview", background=[("selected", "#2244aa")],
              foreground=[("selected", "#ffffff")])
    style.configure("TPanedwindow", background=DVE_BG)
    style.configure("Sash", sashthickness=4, gripcount=8, background=DVE_BG)
    style.configure("TEntry", fieldbackground="#ffffff", padding=(2, 1))
    style.configure("TCombobox", fieldbackground="#ffffff", padding=(2, 1))
    style.configure("TCheckbutton", background=DVE_BG, font=DVE_FONT)
    style.configure("TRadiobutton", background=DVE_BG, font=DVE_FONT)
    style.configure("TScrollbar", background=DVE_BG, troughcolor=DVE_BG)
    return style


class IconCache:
    def __init__(self, root):
        self.root = root
        self._images: dict[str, tk.PhotoImage] = {}

    def get(self, name: str) -> tk.PhotoImage | None:
        bitmap = _ICONS.get(name)
        if bitmap is None:
            return None
        if name in self._images:
            return self._images[name]
        height = len(bitmap)
        width = len(bitmap[0])
        image = tk.PhotoImage(master=self.root, width=width, height=height)
        for y, row in enumerate(bitmap):
            for x, char in enumerate(row):
                color = _PALETTE.get(char)
                if color:
                    image.put(color, (x, y))
        self._images[name] = image
        return image


def dve_menu(root) -> tk.Menu:
    return tk.Menu(root, tearoff=False, font=DVE_FONT, bg=DVE_BG,
                   activebackground="#2244aa", activeforeground="#ffffff")


def tool_button(parent, icon_cache: IconCache, icon: str, command, tip: str,
                hint_var: tk.StringVar | None = None, text: str = ""):
    """Create a compact flat DVE-style toolbar button."""
    image = icon_cache.get(icon)
    kwargs = {
        "command": command,
        "relief": "raised",
        "bd": 1,
        "bg": DVE_BG,
        "activebackground": "#e8e8e4",
        "takefocus": 0,
        "padx": 2,
        "pady": 1,
        "font": DVE_FONT,
    }
    if image is not None:
        kwargs["image"] = image
    if text:
        kwargs["text"] = text
    button = tk.Button(parent, **kwargs)
    if image is not None:
        button.image = image
    if tip:
        if hint_var is not None:
            button.bind("<Enter>", lambda event: hint_var.set(tip), add="+")
            button.bind("<Leave>", lambda event: hint_var.set("Ready"), add="+")
        else:
            _attach_tooltip(button, tip)
    return button


def _attach_tooltip(widget, text: str):
    state = {"window": None, "job": None}

    def show():
        state["job"] = None
        if state["window"] is not None:
            return
        try:
            x = widget.winfo_rootx() + 12
            y = widget.winfo_rooty() + widget.winfo_height() + 4
        except tk.TclError:
            return
        window = tk.Toplevel(widget)
        window.wm_overrideredirect(True)
        window.wm_geometry(f"+{x}+{y}")
        label = tk.Label(window, text=text, background="#ffffe0", relief="solid",
                         borderwidth=1, font=DVE_FONT, padx=4, pady=1)
        label.pack()
        state["window"] = window

    def enter(event):
        leave()
        state["job"] = widget.after(500, show)

    def leave(event=None):
        if state["job"] is not None:
            widget.after_cancel(state["job"])
            state["job"] = None
        if state["window"] is not None:
            try:
                state["window"].destroy()
            except tk.TclError:
                pass
            state["window"] = None

    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Leave>", leave, add="+")
    widget.bind("<Destroy>", leave, add="+")
