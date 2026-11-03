"""Окна персонала: карточка участника, карточка копии (схема шкафа), участники турнира."""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox

import services
import staff_services as S
from db import DatabaseError
from ui import theme as T
from ui.forms import Field, FormDialog, ModalDialog, pick_row
from ui.staff_cols import member_cols, num_col
from ui.widgets import Btn, Col, FilterableTable, ProgressBar, ShelfDiagram, card, divider, label


def _fact(parent, caption, value, col, color=T.TEXT):
    f = tk.Frame(parent, bg=T.PANEL_HI, highlightbackground=T.BORDER, highlightthickness=1)
    f.grid(row=0, column=col, padx=(0, 10), sticky="nsew")
    label(f, caption, 9, T.MUTED).pack(anchor="w", padx=12, pady=(8, 0))
    label(f, value, 13, color, bold=True).pack(anchor="w", padx=12, pady=(0, 8))


# ================================================================ участник
class MemberDialog(ModalDialog):
    """Карточка участника. Данные (профиль, аренды, турниры) подготавливает страница."""
    def __init__(self, parent, member: dict, rentals: list[dict], tournaments: list[dict]):
        super().__init__(parent, member["full_name"])
        sub = member["sub"]
        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=26)
        body.pack()
        label(body, member["full_name"], 22, T.GOLD, head=True, bold=True, wraplength=620, justify="left").pack(anchor="w")
        label(body, f"№ {member['member_id']}  ·  {member['phone'] or '—'}  ·  {member['email'] or '—'}  ·  "
                    f"в клубе с {member['reg_date']:%d.%m.%Y}", 10, T.MUTED).pack(anchor="w", pady=(3, 0))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(12, 12))

        facts = tk.Frame(body, bg=T.PANEL)
        facts.pack(anchor="w")
        if sub["active"]:
            word = services.plural(sub["days_left"], ("день", "дня", "дней"))
            _fact(facts, "Тариф", sub["plan_name"], 0, T.GOLD)
            _fact(facts, "Подписка", f"до {sub['end_date']:%d.%m.%Y}  ({sub['days_left']} {word})", 1,
                  T.TEXT if sub["days_left"] > 7 else T.EMBER)
            _fact(facts, "Игр на руках", f"{member['on_hands']} из {sub['max_rentals']}", 2)
        else:
            _fact(facts, "Тариф", "expired", 0, T.RED)
            _fact(facts, "Подписка", "истекла", 1, T.RED)
            _fact(facts, "Игр на руках", str(member["on_hands"]), 2)
        if sub["active"]:
            bar = ProgressBar(body, height=12)
            bar.pack(fill="x", pady=(12, 0))
            bar.set(sub["progress"], T.GOLD if sub["days_left"] > 7 else T.EMBER)

        label(body, "Сейчас на руках", 12, T.GOLD, bold=True, head=True).pack(anchor="w", pady=(18, 4))
        box = card(body, bg=T.PANEL_HI)
        box.pack(fill="x")
        held = [r for r in rentals if r["return_date"] is None]
        if not held:
            label(box, "Ничего — все игры возвращены", 11, T.MUTED, bg=T.PANEL_HI).pack(anchor="w", padx=14, pady=10)
        for r in held:
            row = tk.Frame(box, bg=T.PANEL_HI)
            row.pack(fill="x", padx=14, pady=5)
            label(row, r["game_title"], 11, T.TEXT, bold=True, bg=T.PANEL_HI).pack(side="left")
            late = r["status"] == "Просрочена"
            label(row, f"вернуть до {r['due_date']:%d.%m.%Y}" + (f"  ·  просрочка {r['overdue_days']} дн." if late else ""),
                  10, T.RED if late else T.MUTED, bg=T.PANEL_HI).pack(side="right")

        past = tournaments
        places = [t["place"] for t in past if t["place"]]
        label(body, f"Турниров сыграно: {len(past)}   ·   лучшее место: {min(places) if places else '—'}   ·   "
                    f"всего аренд за всё время: {len(rentals)}", 10, T.MUTED).pack(anchor="w", pady=(14, 0))
        Btn(body, "Закрыть", self.destroy, kind="ghost").pack(anchor="e", pady=(18, 0))
        self.show()


# ================================================================ копия
class CopyDialog(ModalDialog):
    """Где стоит копия: шкаф / полка / ряд и схема шкафа с подсвеченной ячейкой."""
    def __init__(self, parent, copy: dict, on_edit=None):
        super().__init__(parent, f"Копия № {copy['copy_id']} — {copy['title']}")
        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=26)
        body.pack()
        label(body, copy["title"], 24, T.GOLD, head=True, bold=True, wraplength=560, justify="left").pack(anchor="w")
        label(body, f"Копия № {copy['copy_id']}", 11, T.MUTED).pack(anchor="w", pady=(2, 12))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(0, 14))

        facts = tk.Frame(body, bg=T.PANEL)
        facts.pack(anchor="w")
        _fact(facts, "Состояние", copy["cond_text"], 0)
        _fact(facts, "Куплена", f"{copy['purchase_date']:%d.%m.%Y}", 1)
        _fact(facts, "Статус", copy["status"], 2, T.GREEN if copy["on_shelf"] else T.EMBER)

        h = copy["holder"]
        if h:
            late = h["due_date"] < dt.date.today()
            label(body, f"На руках у: {h['member_name']}  ·  вернуть до {h['due_date']:%d.%m.%Y}"
                  + ("  (просрочено)" if late else ""), 11, T.RED if late else T.TEXT).pack(anchor="w", pady=(12, 0))

        label(body, "Где стоит на полке", 12, T.GOLD, bold=True, head=True).pack(anchor="w", pady=(18, 4))
        loc = card(body, bg=T.PANEL_HI)
        loc.pack(anchor="w")
        for cap, val in (("Шкаф", copy["bookcase"]), ("Полка", copy["shelf_number"]), ("Ряд", copy["row_no"])):
            c = tk.Frame(loc, bg=T.PANEL_HI)
            c.pack(side="left", padx=16, pady=10)
            label(c, val, 28, T.GOLD_HI, bold=True, head=True).pack()
            label(c, cap, 9, T.MUTED).pack()
        ShelfDiagram(body, copy["bookcase"], copy["shelf_number"], copy["row_no"]).pack(anchor="w", pady=(14, 0))

        btns = tk.Frame(body, bg=T.PANEL)
        btns.pack(fill="x", pady=(20, 0))
        if on_edit:
            Btn(btns, "Изменить / переместить", lambda: (self.destroy(), on_edit(copy))).pack(side="left")
        Btn(btns, "Закрыть", self.destroy, kind="ghost").pack(side="right")
        self.show()


# ================================================================ участники турнира
class ParticipantsDialog(ModalDialog):
    """Состав турнира: добавить участника, назначить место, убрать. Закрытие -> on_close (обновить таблицу турниров).
    editable — показывать ли кнопки правки (решает страница по permissions 'participants_edit'); сами сервисы
    всё равно проверяют право по session. Заполненность «записано из мест» — счётчик и полоса над таблицей."""
    def __init__(self, parent, db, session, tournament: dict, participants: list[dict], editable=True, on_close=None):
        super().__init__(parent, "Участники турнира", bg=T.BG)
        self.db, self.session, self.t, self._on_close = db, session, tournament, on_close
        body = tk.Frame(self, bg=T.BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        label(body, tournament["game_title"], 22, T.GOLD, head=True, bold=True).pack(anchor="w")
        label(body, f"{tournament['event_date']:%d.%m.%Y}  ·  {tournament['location'] or 'место не указано'}",
              11, T.MUTED).pack(anchor="w", pady=(2, 0))
        divider(body).pack(fill="x", pady=(10, 8))

        bar = tk.Frame(body, bg=T.BG)
        bar.pack(fill="x", pady=(0, 10))
        self.counter = label(bar, "", 12, T.TEXT, bold=True)
        if editable:
            Btn(bar, "＋ Добавить участника", self.add, padx=14, pady=7, size=10).pack(side="left", padx=(0, 8))
            Btn(bar, "Назначить место", self.place, kind="ghost", padx=14, pady=7, size=10).pack(side="left", padx=(0, 8))
            Btn(bar, "Убрать из турнира", self.remove, kind="danger", padx=14, pady=7, size=10).pack(side="left")
        self.counter.pack(side="right")
        self.fill = ProgressBar(body, height=10)
        self.fill.pack(fill="x", pady=(0, 10))

        cols = [num_col("place", "Место", 80), num_col("member_id", "ID", 60),
                Col("full_name", "ФИО", 240, stretch=True),
                Col("phone", "Телефон", 130, display=lambda r: r["phone"] or "—"),
                Col("email", "Email", 170, stretch=True, display=lambda r: r["email"] or "—")]
        styles = {"p1": {"foreground": T.GOLD_HI}, "p2": {"foreground": "#d5d0c4"}, "p3": {"foreground": "#d99a62"}}
        Btn(body, "Закрыть", self.destroy, kind="ghost").pack(side="bottom", anchor="e", pady=(12, 0))
        self.table = FilterableTable(body, cols, tag_styles=styles, empty_text="Пока никто не записан",
                                     row_tag=lambda r: f"p{r['place']}" if r["place"] in (1, 2, 3) else None,
                                     hint="Золото, серебро и бронза — призовые места")
        self.table.pack(fill="both", expand=True)
        self._show_rows(participants)
        self.resizable(True, True)
        self.minsize(760, 440)
        self.show(size=(900, 580))

    def destroy(self):
        cb, self._on_close = self._on_close, None
        super().destroy()
        if cb:
            cb()

    def _show_rows(self, rows):
        self.table.set_rows(rows)
        n, cap = len(rows), int(self.t["max_participants"])
        full = n >= cap
        self.counter.config(text=f"Записано: {n} из {cap}" + ("  ·  мест нет" if full else f"  ·  свободно {cap - n}"),
                            fg=T.EMBER if full else T.TEXT)
        self.fill.set(min(1.0, n / cap) if cap else 0.0, T.EMBER if full else T.GOLD)

    def _reload(self):
        try:
            self._show_rows(S.list_participants(self.db, self.t["tournament_id"]))
        except DatabaseError as e:
            messagebox.showerror("Ошибка базы данных", str(e), parent=self)

    def _attempt(self, fn, *a):
        try:
            fn(*a)
        except S.StaffError as e:
            messagebox.showwarning("Нельзя выполнить", str(e), parent=self)
        except DatabaseError as e:
            messagebox.showerror("Ошибка базы данных", str(e), parent=self)
        self._reload()

    def _selected(self):
        row = self.table.selected_row()
        if row is None:
            messagebox.showinfo("Ничего не выбрано", "Сначала выберите участника в таблице.", parent=self)
        return row

    def add(self):
        try:
            have = {p["member_id"] for p in S.list_participants(self.db, self.t["tournament_id"])}
            rows = [m for m in S.list_members(self.db) if m["member_id"] not in have]
        except DatabaseError as e:
            messagebox.showerror("Ошибка базы данных", str(e), parent=self)
            return
        if len(have) >= int(self.t["max_participants"]):
            messagebox.showinfo("Мест нет", f"Записано {len(have)} из {self.t['max_participants']}. "
                                            "Увеличьте максимум участников в карточке турнира.", parent=self)
            return
        m = pick_row(self, "Добавить участника в турнир", member_cols(), rows,
                     "Найдите участника фильтрами по любому столбцу")
        if m:
            self._attempt(S.add_participant, self.db, self.session, self.t["tournament_id"], m["member_id"])

    def place(self):
        row = self._selected()
        if row is None:
            return
        FormDialog(self, "Место в турнире", [Field("place", "Место", "int", row["place"], required=False,
                                                   hint="Пусто — снять место. Места не повторяются.")],
                   lambda v, d: S.set_place(self.db, self.session, self.t["tournament_id"], row["member_id"], v["place"]),
                   subtitle=row["full_name"], on_done=self._reload)

    def remove(self):
        row = self._selected()
        if row is None:
            return
        text = f"Убрать «{row['full_name']}» из турнира?"
        if row["place"]:
            text += f"\n\nЕго место ({row['place']}) освободится."
        if messagebox.askyesno("Убрать из турнира", text, parent=self):
            self._attempt(S.remove_participant, self.db, self.session, self.t["tournament_id"], row["member_id"])
