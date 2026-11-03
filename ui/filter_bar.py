"""Панель фильтров (поля + «Найти»/«Сбросить») и простая таблица результатов.

Панель ничего не знает о БД: values() отдаёт «сырые» значения полей, их разбирает
и проверяет services.search_*; таблица только показывает уже отфильтрованные строки.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ui import theme as T
from ui.widgets import Btn, card, label


class FilterBar(tk.Frame):
    def __init__(self, parent, on_search, per_row: int = 4):
        super().__init__(parent, bg=T.BG)
        self.on_search, self.per_row = on_search, per_row
        self._fields: dict[str, tuple[str, tk.StringVar, ttk.Combobox | None]] = {}
        self._opts: dict[str, list[tuple[str, str]]] = {}
        self._grid = tk.Frame(self, bg=T.BG)
        self._grid.pack(fill="x")
        btns = tk.Frame(self, bg=T.BG)
        btns.pack(fill="x", pady=(2, 0))
        Btn(btns, "Найти", lambda: self.on_search(), padx=22, pady=7, size=10).pack(side="left")
        Btn(btns, "✕  Сбросить", self.reset_and_search, kind="ghost", padx=14, pady=7, size=10).pack(side="left", padx=8)
        self.msg = label(btns, "", 10, T.RED, bg=T.BG)
        self.msg.pack(side="left", padx=10)

    def _cell(self, caption: str) -> tk.Frame:
        n = len(self._fields)
        cell = tk.Frame(self._grid, bg=T.BG)
        cell.grid(row=n // self.per_row, column=n % self.per_row, sticky="w", padx=(0, 16), pady=(0, 8))
        label(cell, caption, 9, T.MUTED, bg=T.BG).pack(anchor="w")
        return cell

    def add_entry(self, key: str, caption: str, width: int = 14):
        cell = self._cell(caption)
        var = tk.StringVar()
        ent = tk.Entry(cell, textvariable=var, width=width, bg=T.PANEL_HI, fg=T.TEXT, insertbackground=T.GOLD,
                       relief="flat", font=T.F(11), highlightthickness=1, highlightbackground=T.BORDER,
                       highlightcolor=T.GOLD)
        ent.pack(ipady=4)
        ent.bind("<Return>", lambda e: self.on_search())
        self._fields[key] = ("entry", var, None)

    def add_combo(self, key: str, caption: str, options: list[tuple[str, str]], width: int = 20):
        """options: [(значение, подпись), ...]; первым должен идти пункт «любое» со значением ""."""
        cell = self._cell(caption)
        var = tk.StringVar()
        cb = ttk.Combobox(cell, textvariable=var, state="readonly", width=width, font=T.F(11))
        cb.pack(ipady=2)
        self._fields[key] = ("combo", var, cb)
        self.set_options(key, options)

    def set_options(self, key: str, options: list[tuple[str, str]]):
        """Обновляет список; выбранное значение сохраняется, если оно ещё есть."""
        _, var, cb = self._fields[key]
        # current = self.value(key)
        current = self.value(key) if key in self._opts else ""

        self._opts[key] = list(options)
        cb["values"] = [text for _, text in options]
        texts = {v: t for v, t in options}
        var.set(texts.get(current, options[0][1]))

    def value(self, key: str) -> str:
        kind, var, _ = self._fields[key]
        if kind == "entry":
            return var.get().strip()
        text = var.get()
        return next((v for v, t in self._opts[key] if t == text), "")

    def values(self) -> dict[str, str]:
        return {k: self.value(k) for k in self._fields}

    def reset(self):
        for key, (kind, var, _) in self._fields.items():
            var.set("" if kind == "entry" else self._opts[key][0][1])
        self.msg.config(text="")

    def reset_and_search(self):
        self.reset()
        self.on_search()

    def show_error(self, text: str):
        self.msg.config(text=text)


class ResultTable(tk.Frame):
    """Таблица результатов. cols: [(заголовок, ширина, anchor, stretch, функция строка -> текст)]."""
    def __init__(self, parent, cols, row_tag=None, tag_styles=None, empty_text="Ничего не найдено — измените условия"):
        super().__init__(parent, bg=T.BG)
        self.cols, self.row_tag = cols, row_tag
        info = tk.Frame(self, bg=T.BG)
        info.pack(fill="x", pady=(0, 6))
        self.counter = label(info, "", 10, T.MUTED, bg=T.BG)
        self.counter.pack(side="left")
        wrap = card(self)
        wrap.pack(fill="both", expand=True)
        ids = [f"c{i}" for i in range(len(cols))]
        self.tree = ttk.Treeview(wrap, columns=ids, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        for cid, (title, width, anchor, stretch, _) in zip(ids, cols):
            self.tree.heading(cid, text=title, anchor=anchor)
            self.tree.column(cid, width=width, minwidth=width if not stretch else 90, anchor=anchor, stretch=stretch)
        self.tree.tag_configure("odd", background=T.PANEL)
        self.tree.tag_configure("even", background="#2c2118")
        for tag, opts in (tag_styles or {}).items():
            self.tree.tag_configure(tag, **opts)
        self.empty = tk.Label(self.tree, text=empty_text, fg=T.MUTED, bg=T.PANEL, font=T.F(12, italic=True))

    def set_rows(self, rows: list[dict], total_text: str = "Найдено"):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(rows):
            tags = ["odd" if i % 2 == 0 else "even"]
            extra = self.row_tag(r) if self.row_tag else None
            if extra:
                tags.append(extra)
            self.tree.insert("", "end", values=[c[4](r) for c in self.cols], tags=tags)
        self.counter.config(text=f"{total_text}: {len(rows)}")
        if rows:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.4, anchor="center")
