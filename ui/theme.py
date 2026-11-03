"""Палитра «таверны», шрифты и стили ttk."""
import tkinter as tk
from tkinter import ttk, font as tkfont

BG = "#1a1310"        # дубовый стол
SIDEBAR = "#120c09"
PANEL = "#261c15"
PANEL_HI = "#30241b"
BORDER = "#4a3727"
GOLD = "#d9a441"
GOLD_HI = "#efbf5e"
GOLD_DIM = "#8f6b2b"
EMBER = "#e0703a"
TEXT = "#efe2c8"
MUTED = "#a8957a"
DIM = "#6f604e"
GREEN = "#8bb765"
RED = "#d06048"
DARK_TEXT = "#1a1310"

_HEAD = "Georgia"
_BODY = "Segoe UI"


def init(root: tk.Misc) -> None:
    global _HEAD, _BODY
    have = set(tkfont.families(root))
    _HEAD = next((f for f in ("Georgia", "Palatino Linotype", "Cambria", "DejaVu Serif", "Times New Roman")
                  if f in have), "serif")
    _BODY = next((f for f in ("Segoe UI", "Calibri", "Helvetica Neue", "DejaVu Sans", "Arial")
                  if f in have), "sans-serif")
    apply_styles(root)


def F(size: int = 11, bold: bool = False, head: bool = False, italic: bool = False):
    style = " ".join(s for s, on in (("bold", bold), ("italic", italic)) if on) or "normal"
    return (_HEAD if head else _BODY, size, style)


def apply_styles(root) -> None:
    s = ttk.Style(root)
    s.theme_use("clam")
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                borderwidth=0, rowheight=34, font=F(11))
    s.map("Treeview", background=[("selected", GOLD_DIM)], foreground=[("selected", "#fff6e0")])
    s.configure("Treeview.Heading", background=PANEL_HI, foreground=GOLD, relief="flat",
                font=F(10, True), padding=(10, 9), borderwidth=0)
    s.map("Treeview.Heading", background=[("active", BORDER)])
    s.configure("TCombobox", fieldbackground=PANEL_HI, background=BORDER, foreground=TEXT, arrowcolor=GOLD,
                bordercolor=BORDER, lightcolor=PANEL_HI, darkcolor=PANEL_HI, insertcolor=GOLD, padding=4)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL_HI)], foreground=[("readonly", TEXT)],
          selectbackground=[("readonly", PANEL_HI)], selectforeground=[("readonly", TEXT)],
          background=[("active", GOLD_DIM)])
    for opt, val in (("background", PANEL_HI), ("foreground", TEXT), ("selectBackground", GOLD_DIM),
                     ("selectForeground", "#fff6e0")):
        root.option_add(f"*TCombobox*Listbox.{opt}", val)
    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background=BORDER, troughcolor=PANEL, bordercolor=PANEL,
                    arrowcolor=GOLD, lightcolor=BORDER, darkcolor=BORDER, relief="flat", gripcount=0)
        s.map(f"{orient}.TScrollbar", background=[("active", GOLD_DIM)])
