"""Общие виджеты: кнопки, карточки, таблица с Excel-подобными фильтрами, схема шкафа, кости."""
from __future__ import annotations

import math
import re
import tkinter as tk
from tkinter import ttk

from ui import theme as T


# ------------------------------------------------------------------ мелочи
def card(parent, bg=T.PANEL, border=T.BORDER, **kw) -> tk.Frame:
    return tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1, **kw)


def label(parent, text="", size=11, color=T.TEXT, bold=False, head=False, italic=False, bg=None, **kw):
    return tk.Label(parent, text=text, fg=color, font=T.F(size, bold, head, italic),
                    bg=bg if bg is not None else parent["bg"], **kw)


def divider(parent, ornament=True, bg=None):
    bg = bg if bg is not None else parent["bg"]
    f = tk.Frame(parent, bg=bg)
    tk.Frame(f, bg=T.BORDER, height=1).pack(side="left", fill="x", expand=True)
    if ornament:
        tk.Label(f, text="◆", fg=T.GOLD_DIM, bg=bg, font=T.F(8)).pack(side="left", padx=8)
        tk.Frame(f, bg=T.BORDER, height=1).pack(side="left", fill="x", expand=True)
    return f


def stars(n: int, total: int = 5) -> str:
    return "●" * n + "○" * (total - n)


def fmt_players(lo: int, hi: int) -> str:
    return str(lo) if lo == hi else f"{lo}–{hi}"


def enable_mousewheel(canvas: tk.Canvas) -> None:
    def on_wheel(e):
        if e.num == 4:
            d = -1
        elif e.num == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        canvas.yview_scroll(d, "units")

    def enter(_):
        canvas.bind_all("<MouseWheel>", on_wheel)
        canvas.bind_all("<Button-4>", on_wheel)
        canvas.bind_all("<Button-5>", on_wheel)

    def leave(_):
        w = canvas.winfo_containing(*canvas.winfo_pointerxy())
        if w is not None and str(w).startswith(str(canvas)):
            return
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.unbind_all(seq)

    canvas.bind("<Enter>", enter)
    canvas.bind("<Leave>", leave)


class Btn(tk.Label):
    """Плоская кнопка. kind: primary (золото) | ghost | danger."""
    KINDS = {"primary": (T.GOLD, T.GOLD_HI, T.DARK_TEXT),
             "ghost": (T.PANEL_HI, T.BORDER, T.TEXT),
             "danger": (T.PANEL_HI, "#5a2c22", T.RED)}

    def __init__(self, parent, text, command=None, kind="primary", padx=20, pady=9, size=11):
        self._bg, self._hover, fg = self.KINDS[kind]
        super().__init__(parent, text=text, bg=self._bg, fg=fg, font=T.F(size, True),
                         padx=padx, pady=pady, cursor="hand2")
        self._cmd = command
        self._enabled = True
        self.bind("<Enter>", lambda e: self._enabled and self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, e):
        if self._enabled and self._cmd and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self._cmd()

    def set_enabled(self, on: bool):
        self._enabled = on
        self.config(cursor="hand2" if on else "arrow", bg=self._bg if on else T.BORDER,
                    fg=self.KINDS["primary"][2] if on and self._bg == T.GOLD else (T.TEXT if on else T.DIM))


class ProgressBar(tk.Canvas):
    def __init__(self, parent, height=14, color=T.GOLD, track=T.BG, bg=T.PANEL):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0)
        self.value, self.color, self.track = 0.0, color, track
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, value: float, color=None):
        self.value = max(0.0, min(1.0, value))
        if color:
            self.color = color
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        self.create_rectangle(0, 0, w, h, fill=self.track, outline=T.BORDER)
        if self.value > 0:
            self.create_rectangle(2, 2, 2 + (w - 4) * self.value, h - 2, fill=self.color, outline="")
            self.create_rectangle(2, 2, 2 + (w - 4) * self.value, 2 + (h - 4) // 3, fill=T.GOLD_HI
                                  if self.color == T.GOLD else self.color, outline="", stipple="gray50")


class Tile(tk.Frame):
    """Плитка со значением и подписью."""
    def __init__(self, parent, caption, value="—", color=T.GOLD):
        super().__init__(parent, bg=T.PANEL, highlightbackground=T.BORDER, highlightthickness=1)
        self.val = tk.Label(self, text=value, fg=color, bg=T.PANEL, font=T.F(26, True, head=True))
        self.val.pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(self, text=caption, fg=T.MUTED, bg=T.PANEL, font=T.F(10)).pack(anchor="w", padx=18, pady=(0, 14))

    def set(self, value, color=None):
        self.val.config(text=value, **({"fg": color} if color else {}))


def page_header(parent, title: str, subtitle: str = ""):
    f = tk.Frame(parent, bg=T.BG)
    label(f, title, 26, T.GOLD, head=True).pack(anchor="w")
    if subtitle:
        label(f, subtitle, 11, T.MUTED).pack(anchor="w", pady=(2, 0))
    divider(f).pack(fill="x", pady=(12, 0))
    return f


# ------------------------------------------------------------------ кости
def _rounded(cx, cy, half, r, angle):
    pts = []
    for (sx, sy) in ((1, -1), (1, 1), (-1, 1), (-1, -1)):
        ccx, ccy = sx * (half - r), sy * (half - r)
        start = {(1, -1): -90, (1, 1): 0, (-1, 1): 90, (-1, -1): 180}[(sx, sy)]
        for k in range(6):
            a = math.radians(start + k * 18)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    ca, sa = math.cos(angle), math.sin(angle)
    out = []
    for x, y in pts:
        out += [cx + x * ca - y * sa, cy + x * sa + y * ca]
    return out


_PIPS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)],
         4: [(-1, -1), (1, -1), (-1, 1), (1, 1)], 5: [(-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)],
         6: [(-1, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (1, 1)]}


def draw_die(c: tk.Canvas, cx, cy, size, value, angle=0.0, body="#efe2c8", pip=T.DARK_TEXT):
    half = size / 2
    c.create_polygon(_rounded(cx + 4, cy + 6, half, size * 0.18, angle), fill="#0b0705", outline="", smooth=False)
    c.create_polygon(_rounded(cx, cy, half, size * 0.18, angle), fill=body, outline=T.GOLD_DIM, width=2)
    ca, sa = math.cos(angle), math.sin(angle)
    for px, py in _PIPS[value]:
        x, y = px * size * 0.26, py * size * 0.26
        X, Y = cx + x * ca - y * sa, cy + x * sa + y * ca
        r = size * 0.07
        c.create_oval(X - r, Y - r, X + r, Y + r, fill=pip, outline="")


# ------------------------------------------------------------------ схема шкафа
class ShelfDiagram(tk.Canvas):
    """Шкаф: 4 полки (нумерация снизу вверх) × 8 рядов; нужная ячейка подсвечена."""
    def __init__(self, parent, bookcase: str, shelf: int, row: int, w=400, h=246):
        super().__init__(parent, width=w, height=h, bg=T.PANEL, highlightthickness=0)
        left, top, right, bottom = 46, 34, w - 14, h - 48
        self.create_text((left + right) / 2, 14, text=f"Шкаф {bookcase}", fill=T.GOLD, font=T.F(11, True, head=True))
        self.create_rectangle(left - 6, top - 6, right + 6, bottom + 6, fill="#3a2a1d", outline=T.GOLD_DIM, width=2)
        shelf_h = (bottom - top) / 4
        slot_w = (right - left) / 8
        for s in range(1, 5):                      # полка 4 — сверху, 1 — снизу
            y0 = top + (4 - s) * shelf_h
            self.create_rectangle(left, y0, right, y0 + shelf_h, fill="#1c140f", outline="#5a4230")
            self.create_text(left - 20, y0 + shelf_h / 2, text=str(s), fill=T.MUTED, font=T.F(10, True))
            for r in range(1, 9):
                x0 = left + (r - 1) * slot_w
                hit = (s == shelf and r == row)
                self.create_rectangle(x0 + 4, y0 + 8, x0 + slot_w - 4, y0 + shelf_h - 5,
                                      fill=T.GOLD if hit else "#2f2218",
                                      outline=T.GOLD_HI if hit else "#46341f", width=2 if hit else 1)
            self.create_rectangle(left, y0 + shelf_h - 4, right, y0 + shelf_h, fill="#5a4230", outline="")
        for r in range(1, 9):
            self.create_text(left + (r - 0.5) * slot_w, bottom + 17, text=str(r),
                             fill=T.GOLD if r == row else T.MUTED, font=T.F(10, r == row))
        self.create_text(14, (top + bottom) / 2, text="полка", fill=T.DIM, font=T.F(8), angle=90)
        self.create_text((left + right) / 2, h - 4, text="ряд", fill=T.DIM, font=T.F(8), anchor="s")


# ------------------------------------------------------------------ фильтры в стиле Excel
_NUM = re.compile(r"^-?\d+$")


def _tok_sort(tok: str):
    return (0, int(tok), "") if _NUM.match(tok) else (1, 0, tok.lower())


def _match(query: str, text: str) -> bool:
    """Совпадение по началу слова: «ма» найдёт «Манчкин» и «Мафия»; «go» — «good»."""
    q, t = query.strip().lower(), text.lower()
    if not q:
        return True
    i = t.find(q)
    while i != -1:
        if i == 0 or not t[i - 1].isalnum():
            return True
        i = t.find(q, i + 1)
    return False


class FilterButton(tk.Label):
    def __init__(self, parent, title, command):
        super().__init__(parent, text=f"{title}  ▾", bg=T.PANEL_HI, fg=T.TEXT, font=T.F(10, True),
                         padx=12, pady=6, cursor="hand2", highlightthickness=1, highlightbackground=T.BORDER)
        self.title, self.n = title, 0
        self.bind("<Enter>", lambda e: self.config(bg=T.BORDER))
        self.bind("<Leave>", lambda e: self._paint())
        self.bind("<Button-1>", lambda e: command(self))

    def set_active(self, n: int):
        self.n = n
        self._paint()

    def _paint(self):
        if self.n:
            self.config(text=f"{self.title} · {self.n}  ▾", bg=T.GOLD_DIM, fg="#fff6e0", highlightbackground=T.GOLD)
        else:
            self.config(text=f"{self.title}  ▾", bg=T.PANEL_HI, fg=T.TEXT, highlightbackground=T.BORDER)


class FilterPopup(tk.Toplevel):
    """Выпадающее окно: поиск по вводу + флажки. Ввод оставляет в списке и отмечает подходящие значения."""
    def __init__(self, anchor: tk.Widget, title: str, options: list[tuple[str, str]],
                 selected: set | None, on_apply):
        super().__init__(anchor)
        self.overrideredirect(True)
        self.configure(bg=T.GOLD_DIM)
        self.options, self.on_apply = options, on_apply
        self.vars = {v: tk.BooleanVar(value=(selected is None or v in selected)) for v, _ in options}
        self.checks: dict[str, tk.Checkbutton] = {}

        body = tk.Frame(self, bg=T.PANEL, padx=12, pady=12)
        body.pack(padx=1, pady=1)
        label(body, title, 11, T.GOLD, bold=True, head=True).pack(anchor="w")
        self.query = tk.StringVar()
        ent = tk.Entry(body, textvariable=self.query, bg=T.PANEL_HI, fg=T.TEXT, insertbackground=T.GOLD,
                       relief="flat", font=T.F(11), highlightthickness=1, highlightbackground=T.BORDER,
                       highlightcolor=T.GOLD, width=28)
        ent.pack(fill="x", pady=(8, 6), ipady=4)
        label(body, "Начните вводить — список сократится", 9, T.DIM).pack(anchor="w")

        quick = tk.Frame(body, bg=T.PANEL)
        quick.pack(fill="x", pady=(6, 4))
        for txt, val in (("Выбрать все", True), ("Снять все", False)):
            b = tk.Label(quick, text=txt, fg=T.GOLD, bg=T.PANEL, font=T.F(10), cursor="hand2")
            b.pack(side="left", padx=(0, 14))
            b.bind("<Button-1>", lambda e, v=val: self._set_visible(v))

        box = tk.Frame(body, bg=T.BG, highlightbackground=T.BORDER, highlightthickness=1)
        box.pack(fill="both")
        self.canvas = tk.Canvas(box, bg=T.BG, highlightthickness=0, width=270, height=min(230, 28 * len(options) + 4))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        if len(options) > 8:
            sb.pack(side="right", fill="y")
        self.inner = tk.Frame(self.canvas, bg=T.BG)
        self.canvas.create_window(0, 0, window=self.inner, anchor="nw", tags="in")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for v, text in options:
            cb = tk.Checkbutton(self.inner, text=text, variable=self.vars[v], bg=T.BG, fg=T.TEXT,
                                selectcolor=T.PANEL_HI, activebackground=T.PANEL_HI, activeforeground=T.GOLD,
                                font=T.F(11), anchor="w", highlightthickness=0, bd=0, padx=6)
            cb.pack(fill="x", ipady=2)
            self.checks[v] = cb
        enable_mousewheel(self.canvas)

        btns = tk.Frame(body, bg=T.PANEL)
        btns.pack(fill="x", pady=(12, 0))
        Btn(btns, "Применить", self._apply, padx=16, pady=7, size=10).pack(side="left")
        Btn(btns, "Отмена", self.close, kind="ghost", padx=16, pady=7, size=10).pack(side="left", padx=8)

        self.query.trace_add("write", lambda *_: self._on_query())
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Return>", lambda e: self._apply())
        self.bind("<Button-1>", self._outside)
        # позиция под кнопкой
        self.update_idletasks()
        x = anchor.winfo_rootx()
        y = anchor.winfo_rooty() + anchor.winfo_height() + 4
        x = max(0, min(x, self.winfo_screenwidth() - self.winfo_reqwidth() - 8))
        self.geometry(f"+{x}+{y}")
        self.wait_visibility()
        try:                                    # фильтр может открываться поверх модального окна
            self._prev_grab = self.grab_current()
        except tk.TclError:
            self._prev_grab = None
        self.grab_set()
        ent.focus_set()

    def _visible(self):
        return [v for v, text in self.options if _match(self.query.get(), text)]

    def _on_query(self):
        vis = set(self._visible())
        for v, cb in self.checks.items():
            if v in vis:
                cb.pack(fill="x", ipady=2)
            else:
                cb.pack_forget()
        if self.query.get().strip():
            for v in self.vars:
                self.vars[v].set(v in vis)
        self.canvas.yview_moveto(0)

    def _set_visible(self, val: bool):
        for v in self._visible():
            self.vars[v].set(val)

    def _outside(self, e):
        if not (self.winfo_rootx() <= e.x_root < self.winfo_rootx() + self.winfo_width() and
                self.winfo_rooty() <= e.y_root < self.winfo_rooty() + self.winfo_height()):
            self.close()

    def _apply(self):
        self.on_apply({v for v, var in self.vars.items() if var.get()})
        self.close()

    def close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        prev = getattr(self, "_prev_grab", None)
        self.destroy()
        if prev is not None:                    # вернуть модальность окну, из которого открыли фильтр
            try:
                prev.grab_set()
            except tk.TclError:
                pass


class Col:
    """Описание столбца таблицы.
    display(row) — текст в ячейке; tokens(row) — значения для фильтра (set строк);
    label(token) — подпись значения в окне фильтра; sort(row) — ключ сортировки."""
    def __init__(self, key, title, width, anchor="w", display=None, tokens=None, label=None, sort=None, stretch=False):
        self.key, self.title, self.width, self.anchor, self.stretch = key, title, width, anchor, stretch
        self.display = display or (lambda r: "" if r[key] is None else str(r[key]))
        self.tokens = tokens or (lambda r: {self.display(r)})
        self.label = label or (lambda t: t)
        self.sort = sort or (lambda r: r[key])


class FilterableTable(tk.Frame):
    """Таблица с фильтром по каждому столбцу (как автофильтр в Excel), сортировкой по клику на заголовок."""
    def __init__(self, parent, cols: list[Col], on_open=None, row_tag=None, tag_styles=None,
                 empty_text="Ничего не найдено — измените фильтры", hint=""):
        super().__init__(parent, bg=T.BG)
        self.cols, self.on_open, self.row_tag = cols, on_open, row_tag
        self.rows: list[dict] = []
        self.filters: dict[str, set | None] = {c.key: None for c in cols}
        self.sort_key, self.sort_rev = None, False
        self._by_iid: dict[str, dict] = {}
        self._popup: FilterPopup | None = None

        self.bar = tk.Frame(self, bg=T.BG)
        self.bar.pack(fill="x")
        self.btns = {c.key: FilterButton(self.bar, c.title, lambda b, c=c: self._open_filter(c, b)) for c in cols}
        self.reset = Btn(self.bar, "✕  Сбросить", self._reset, kind="ghost", padx=12, pady=5, size=10)
        self.bar.bind("<Configure>", lambda e: self._reflow())

        info = tk.Frame(self, bg=T.BG)
        info.pack(fill="x", pady=(2, 6))
        self.counter = label(info, "", 10, T.MUTED, bg=T.BG)
        self.counter.pack(side="left")
        label(info, hint, 10, T.DIM, italic=True, bg=T.BG).pack(side="right")

        wrap = card(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=[c.key for c in cols], show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        for c in cols:
            self.tree.heading(c.key, text=c.title, anchor=c.anchor, command=lambda k=c.key: self._sort(k))
            self.tree.column(c.key, width=c.width, minwidth=c.width if not c.stretch else 90, anchor=c.anchor, stretch=c.stretch)
        self.tree.tag_configure("odd", background=T.PANEL)
        self.tree.tag_configure("even", background="#2c2118")
        for tag, opts in (tag_styles or {}).items():
            self.tree.tag_configure(tag, **opts)
        self.empty = tk.Label(self.tree, text=empty_text, fg=T.MUTED, bg=T.PANEL, font=T.F(12, italic=True))
        if on_open:
            self.tree.bind("<Double-1>", self._dbl)
            self.tree.bind("<Return>", lambda e: self._open_selected())

    # ---- данные
    def set_rows(self, rows: list[dict]):
        self.rows = rows
        self._refresh()

    def _refresh(self):
        shown = [r for r in self.rows
                 if all(f is None or (c.tokens(r) & f) for c in self.cols for f in [self.filters[c.key]])]
        if self.sort_key:
            col = next(c for c in self.cols if c.key == self.sort_key)
            shown.sort(key=lambda r: (col.sort(r) is None, col.sort(r)), reverse=self.sort_rev)
        self.tree.delete(*self.tree.get_children())
        self._by_iid = {}
        for i, r in enumerate(shown):
            tags = ["odd" if i % 2 == 0 else "even"]
            if self.row_tag and self.row_tag(r):
                tags.append(self.row_tag(r))
            iid = str(i)
            self._by_iid[iid] = r
            self.tree.insert("", "end", iid=iid, values=[c.display(r) for c in self.cols], tags=tags)
        for c in self.cols:
            arrow = (" ▼" if self.sort_rev else " ▲") if c.key == self.sort_key else ""
            self.tree.heading(c.key, text=c.title + arrow)
            f = self.filters[c.key]
            self.btns[c.key].set_active(0 if f is None else len(f))
        active = any(f is not None for f in self.filters.values())
        self.counter.config(text=f"Показано: {len(shown)} из {len(self.rows)}")
        if shown:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.4, anchor="center")
        self._reflow(active)

    def _reflow(self, show_reset=None):
        if show_reset is None:
            show_reset = any(f is not None for f in self.filters.values())
        width = max(self.bar.winfo_width(), 300)
        if not show_reset:
            self.reset.place_forget()
        items = list(self.btns.values()) + ([self.reset] if show_reset else [])
        x = y = rowh = 0
        for w in items:
            rw, rowh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x + rw > width and x > 0:
                x, y = 0, y + rowh + 8
            w.place(x=x, y=y)
            x += rw + 8
        self.bar.configure(height=y + rowh + 8)

    # ---- действия
    def _open_filter(self, col: Col, btn: FilterButton):
        tokens = set()
        for r in self.rows:
            tokens |= col.tokens(r)
        options = [(t, col.label(t)) for t in sorted(tokens, key=_tok_sort)]
        if not options:
            return

        def apply(sel):
            self.filters[col.key] = None if len(sel) == len(options) else sel
            self._refresh()
        self._popup = FilterPopup(btn, col.title, options, self.filters[col.key], apply)

    def _reset(self):
        self.filters = {c.key: None for c in self.cols}
        self._refresh()

    def _sort(self, key):
        self.sort_rev = (not self.sort_rev) if self.sort_key == key else False
        self.sort_key = key
        self._refresh()

    def _dbl(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            self.on_open(self._by_iid[iid])

    def _open_selected(self):
        row = self.selected_row()
        if row is not None:
            self.on_open(row)

    def selected_row(self):
        """Выбранная строка (словарь) или None."""
        sel = self.tree.selection()
        return self._by_iid.get(sel[0]) if sel else None
