"""Модальные окна рабочего места персонала: форма ввода и выбор строки из таблицы с Excel-фильтрами."""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import ttk

from db import DatabaseError
from staff_services import StaffError
from ui import theme as T
from ui.widgets import Btn, Col, FilterableTable, divider, label


def fmt_date(d) -> str:
    return f"{d:%d.%m.%Y}" if d else ""


def parse_date(text: str) -> dt.date:
    t = text.strip()
    for f in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(t, f).date()
        except ValueError:
            pass
    raise ValueError(t)


# ================================================================ основа модальных окон
class ModalDialog(tk.Toplevel):
    """Модальное окно по центру главного. Если открыто поверх другого модального окна —
    после закрытия возвращает ему захват (иначе нижнее окно «отпускало» бы фокус)."""
    def __init__(self, parent, title: str, bg=T.PANEL):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=bg)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self._parent, self._prev_grab = parent, None
        self.protocol("WM_DELETE_WINDOW", self.destroy)       # крестик тоже проходит через наш destroy
        self.bind("<Escape>", lambda e: self.destroy())

    def show(self, size: tuple[int, int] | None = None):
        self.update_idletasks()
        top = self._parent.winfo_toplevel()
        w, h = size or (self.winfo_reqwidth(), self.winfo_reqheight())
        x = top.winfo_rootx() + (top.winfo_width() - w) // 2
        y = top.winfo_rooty() + max(20, (top.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}" if size else f"+{max(0, x)}+{max(0, y)}")
        self.wait_visibility()
        try:
            self._prev_grab = self.grab_current()
        except tk.TclError:
            self._prev_grab = None
        self.grab_set()
        self.focus_set()

    def destroy(self):
        prev, self._prev_grab = self._prev_grab, None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        super().destroy()
        if prev is not None:
            try:
                prev.grab_set()
            except tk.TclError:
                pass


# ================================================================ форма ввода
class Field:
    """Поле формы. kind: text | int | float | date | combo | pick | readonly.
    combo:  options = [(значение, подпись), ...]
    pick:   pick(dialog) -> (значение, подпись, payload) или None; default = (значение, подпись)"""
    def __init__(self, key, title, kind="text", default=None, options=None, required=True, hint="", pick=None):
        self.key, self.title, self.kind, self.default = key, title, kind, default
        self.options, self.required, self.hint, self.pick = options or [], required, hint, pick


class FormDialog(ModalDialog):
    """on_save(values, dialog): сохраняет; бросает StaffError/DatabaseError — текст покажется в окне;
    вернёт False — окно останется открытым без сообщения (например, пользователь отказался в подтверждении).
    on_pick(dialog, key, value, payload) вызывается после выбора значения в поле pick."""
    def __init__(self, parent, title, fields: list[Field], on_save, submit="Сохранить", subtitle="",
                 on_done=None, on_pick=None, width=480):
        super().__init__(parent, title)
        self.fields = {f.key: f for f in fields}
        self.on_save, self.on_done, self.on_pick = on_save, on_done, on_pick
        self.vars: dict[str, tk.StringVar] = {}
        self.picked: dict[str, object] = {}
        self.payload: dict[str, object] = {}
        self.wrap = width

        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=24)
        body.pack()
        label(body, title, 20, T.GOLD, head=True, bold=True).pack(anchor="w")
        if subtitle:
            label(body, subtitle, 10, T.MUTED, wraplength=width, justify="left").pack(anchor="w", pady=(3, 0))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(10, 2))
        first = None
        for f in fields:
            w = self._add_field(body, f)
            first = first or (w if f.kind in ("text", "int", "float", "date") else None)
        self.note = label(body, "", 10, T.MUTED, wraplength=width, justify="left")
        self.note.pack(anchor="w", pady=(10, 0))
        self.error = label(body, "", 10, T.RED, wraplength=width, justify="left")
        self.error.pack(anchor="w", pady=(6, 0))
        btns = tk.Frame(body, bg=T.PANEL)
        btns.pack(fill="x", pady=(14, 0))
        Btn(btns, submit, self._submit).pack(side="left")
        Btn(btns, "Отмена", self.destroy, kind="ghost").pack(side="left", padx=10)
        self.bind("<Return>", lambda e: self._submit())
        self.show()
        if first is not None:
            first.focus_set()

    # ---- построение
    def _entry(self, parent, var, readonly=False):
        e = tk.Entry(parent, textvariable=var, width=38, bg=T.PANEL_HI, fg=T.TEXT, insertbackground=T.GOLD,
                     relief="flat", font=T.F(11), highlightthickness=1, highlightbackground=T.BORDER,
                     highlightcolor=T.GOLD, readonlybackground=T.PANEL_HI)
        if readonly:
            e.config(state="readonly")
        return e

    def _add_field(self, body, f: Field):
        star = " *" if f.required and f.kind != "readonly" else ""
        label(body, f.title + star, 10, T.MUTED).pack(anchor="w", pady=(10, 3))
        var = tk.StringVar()
        self.vars[f.key] = var
        if f.kind == "combo":
            labels = [text for _, text in f.options]
            w = ttk.Combobox(body, textvariable=var, values=labels, state="readonly", font=T.F(11))
            w.pack(fill="x", ipady=3)
            var.set(next((text for v, text in f.options if v == f.default), ""))
        elif f.kind == "pick":
            row = tk.Frame(body, bg=T.PANEL)
            row.pack(fill="x")
            w = self._entry(row, var, readonly=True)
            w.pack(side="left", fill="x", expand=True, ipady=6)
            w.bind("<Button-1>", lambda e, k=f.key: self._pick(k))
            Btn(row, "Выбрать…", lambda k=f.key: self._pick(k), kind="ghost", padx=14, pady=6, size=10
                ).pack(side="left", padx=(8, 0))
            if f.default:
                self.picked[f.key], text = f.default
                var.set(text)
        else:
            w = self._entry(body, var, readonly=(f.kind == "readonly"))
            w.pack(fill="x", ipady=6)
            var.set(self._fmt(f.kind, f.default))
        if f.hint:
            label(body, f.hint, 9, T.DIM, wraplength=self.wrap, justify="left").pack(anchor="w", pady=(2, 0))
        return w

    @staticmethod
    def _fmt(kind, v) -> str:
        if v is None:
            return ""
        if kind == "date":
            return fmt_date(v)
        if kind == "float":
            return f"{v:.12g}"          # не «:g»: он режет до 6 цифр (12345.67 -> «12345.7») и портит цену при правке
        return str(v)

    # ---- доступ для обработчиков
    def set_value(self, key: str, value):
        self.vars[key].set(self._fmt(self.fields[key].kind, value))

    def set_note(self, text: str, color=T.MUTED):
        self.note.config(text=text, fg=color)

    def confirm(self, title: str, text: str) -> bool:
        from tkinter import messagebox
        return messagebox.askyesno(title, text, parent=self)

    @staticmethod
    def _parse(f: Field, raw: str):
        try:
            if f.kind == "int":
                return int(raw)
            if f.kind == "float":
                return float(raw.replace(",", "."))
            if f.kind == "date":
                return parse_date(raw)
        except ValueError:
            msg = {"int": "целое число", "float": "число (например, 450 или 99,5)",
                   "date": "дата в формате ДД.ММ.ГГГГ"}[f.kind]
            raise ValueError(f"Поле «{f.title}»: нужно {msg}.") from None
        return raw

    # ---- действия
    def _pick(self, key):
        res = self.fields[key].pick(self)
        if not res:
            return
        value, text, payload = res
        self.picked[key], self.payload[key] = value, payload
        self.vars[key].set(text)
        self.error.config(text="")
        if self.on_pick:
            self.on_pick(self, key, value, payload)

    def _collect(self) -> dict:
        out = {}
        for key, f in self.fields.items():
            raw = self.vars[key].get().strip()
            if f.kind == "readonly":
                out[key] = f.default
            elif f.kind == "pick":
                v = self.picked.get(key)
                if v is None and f.required:
                    raise ValueError(f"Выберите значение: «{f.title}».")
                out[key] = v
            elif f.kind == "combo":
                v = next((v for v, text in f.options if text == raw), None)
                if v is None and f.required:
                    raise ValueError(f"Выберите значение: «{f.title}».")
                out[key] = v
            elif not raw:
                if f.required:
                    raise ValueError(f"Заполните поле «{f.title}».")
                out[key] = None
            else:
                out[key] = self._parse(f, raw)
        return out

    def _submit(self):
        self.error.config(text="")
        try:
            result = self.on_save(self._collect(), self)
        except (ValueError, StaffError, DatabaseError) as e:
            self.error.config(text=str(e))
            return
        if result is False:
            return
        self.destroy()
        if self.on_done:
            self.on_done()


# ================================================================ выбор строки из таблицы
class PickerDialog(ModalDialog):
    """Таблица с Excel-фильтрами по каждому столбцу; выбор — двойной клик или кнопка «Выбрать»."""
    def __init__(self, parent, title: str, cols: list[Col], rows: list[dict], subtitle: str = "",
                 empty_text: str = "Ничего не найдено — измените фильтры"):
        super().__init__(parent, title, bg=T.BG)
        self.result = None
        body = tk.Frame(self, bg=T.BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        label(body, title, 20, T.GOLD, head=True, bold=True).pack(anchor="w")
        if subtitle:
            label(body, subtitle, 10, T.MUTED).pack(anchor="w", pady=(2, 0))
        divider(body).pack(fill="x", pady=(10, 10))
        btns = tk.Frame(body, bg=T.BG)
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        Btn(btns, "Выбрать", lambda: self._choose(None)).pack(side="left")
        Btn(btns, "Отмена", self.destroy, kind="ghost").pack(side="left", padx=10)
        self.table = FilterableTable(body, cols, on_open=self._choose, empty_text=empty_text,
                                     hint="Двойной клик по строке — выбрать")
        self.table.pack(fill="both", expand=True)
        self.table.set_rows(rows)
        self.resizable(True, True)
        self.minsize(760, 460)
        self.show(size=(1000, 600))

    def _choose(self, row):
        row = row or self.table.selected_row()
        if row is None:
            return
        self.result = row
        self.destroy()


def pick_row(parent, title: str, cols: list[Col], rows: list[dict], subtitle: str = "", **kw):
    """Показывает окно выбора и ждёт его закрытия. Возвращает выбранную строку или None."""
    dlg = PickerDialog(parent, title, cols, rows, subtitle, **kw)
    parent.wait_window(dlg)
    return dlg.result
