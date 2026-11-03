"""Страницы рабочего места персонала. Права берутся из staff_services.ROLE_CAPS (can)."""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox

import services
import staff_services as S
from db import DatabaseError
from ui import theme as T
from ui.dialogs import GameDialog
from ui.forms import Field, FormDialog, pick_row
from ui.staff_cols import copy_pick_cols, date_col, game_pick_cols, member_cols, num_col, stars_col
from ui.staff_dialogs import CopyDialog, MemberDialog, ParticipantsDialog
from ui.widgets import Btn, Col, FilterableTable, Tile, card, divider, label, page_header, stars


# ============================================================ основа страниц с таблицей
class TablePage(tk.Frame):
    TITLE, SUBTITLE, HINT = "", "", ""
    TAGS: dict = {}

    def __init__(self, owner):
        super().__init__(owner.content, bg=T.BG)
        self.o, self.db, self.session = owner, owner.db, owner.session
        page_header(self, self.TITLE, self.SUBTITLE).pack(fill="x")
        self.toolbar = tk.Frame(self, bg=T.BG)
        self.toolbar.pack(fill="x", pady=(12, 0))
        self.table = FilterableTable(self, self.columns(), on_open=self.open_row, row_tag=self.row_tag,
                                     tag_styles=self.TAGS, hint=self.HINT)
        self.table.pack(fill="both", expand=True, pady=(10, 0))
        self.build_toolbar()

    # --- что переопределяют страницы
    def columns(self) -> list[Col]:
        raise NotImplementedError

    def load(self) -> list[dict]:
        raise NotImplementedError

    def build_toolbar(self):
        pass

    def open_row(self, row):
        pass

    def row_tag(self, row):
        return None

    # --- общее
    def refresh(self):
        self.table.set_rows(self.load())

    def button(self, text, command, kind="primary"):
        b = Btn(self.toolbar, text, command, kind=kind, padx=16, pady=7, size=10)
        b.pack(side="left", padx=(0, 8))
        return b

    def selected(self, what="строку"):
        row = self.table.selected_row()
        if row is None:
            messagebox.showinfo("Ничего не выбрано", f"Сначала выберите {what} в таблице.", parent=self)
        return row

    def attempt(self, fn, *args, **kw):
        """Вызов сервиса с показом ошибок. Возвращает (успех, результат)."""
        try:
            return True, fn(*args, **kw)
        except S.StaffError as e:
            messagebox.showwarning("Нельзя выполнить", str(e), parent=self)
        except DatabaseError as e:
            messagebox.showerror("Ошибка базы данных", str(e), parent=self)
        return False, None

    def ask_delete(self, title, text) -> bool:
        return messagebox.askyesno(title, text, icon="warning", parent=self)


# ============================================================ обзор
class DashboardPage(tk.Frame):
    def __init__(self, owner):
        super().__init__(owner.content, bg=T.BG)
        self.o = owner
        self.title = label(self, "", 26, T.GOLD, head=True)
        self.title.pack(anchor="w")
        self.sub = label(self, "", 11, T.MUTED)
        self.sub.pack(anchor="w", pady=(2, 0))
        divider(self).pack(fill="x", pady=(12, 16))

        quick = tk.Frame(self, bg=T.BG)
        quick.pack(fill="x")
        if S.can(owner.session, "rent"):
            Btn(quick, "＋ Выдать игру", lambda: owner.quick("rentals", "issue"), padx=18, pady=9).pack(side="left", padx=(0, 10))
        Btn(quick, "К выдачам и возвратам", lambda: owner.navigate("rentals"), kind="ghost", padx=18, pady=9
            ).pack(side="left")

        tiles = tk.Frame(self, bg=T.BG)
        tiles.pack(fill="x", pady=(16, 0))
        self.tiles = {}
        for i, cap in enumerate(("Игр на руках", "Просрочено", "Активных подписок", "Свободных копий")):
            t = Tile(tiles, cap)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            tiles.columnconfigure(i, weight=1, uniform="t")
            self.tiles[cap] = t

        cols = tk.Frame(self, bg=T.BG)
        cols.pack(fill="both", expand=True, pady=(16, 0))
        for i in (0, 1):
            cols.columnconfigure(i, weight=1, uniform="c")
        self.late_box = self._panel(cols, "Просроченные возвраты", 0)
        self.next_box = self._panel(cols, "Ближайшие турниры", 1)

    def _panel(self, parent, title, col):
        c = card(parent)
        c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 12, 0))
        label(c, title, 13, T.GOLD, head=True, bold=True).pack(anchor="w", padx=18, pady=(14, 6))
        inner = tk.Frame(c, bg=T.PANEL)
        inner.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        return inner

    def refresh(self):
        ses, today = self.o.session, dt.date.today()
        d = S.get_overview(self.o.db, today)
        self.title.config(text=f"Здравствуйте, {ses.first_name}!")
        self.sub.config(text=f"{ses.position}  ·  сегодня {today:%d.%m.%Y}")
        self.tiles["Игр на руках"].set(str(d["on_hands"]))
        self.tiles["Просрочено"].set(str(len(d["overdue"])), T.RED if d["overdue"] else T.GREEN)
        self.tiles["Активных подписок"].set(f"{d['members_active']} из {d['members']}")
        self.tiles["Свободных копий"].set(f"{d['copies_free']} из {d['copies']}")

        for box in (self.late_box, self.next_box):
            for w in box.winfo_children():
                w.destroy()
        if not d["overdue"]:
            label(self.late_box, "Просрочек нет — все игры в срок", 11, T.GREEN).pack(anchor="w", pady=4)
        for r in d["overdue"][:6]:
            row = tk.Frame(self.late_box, bg=T.PANEL)
            row.pack(fill="x", pady=3)
            label(row, f"{S.short_name(r['member_name'])} — {r['game_title']}", 11, T.TEXT).pack(side="left")
            label(row, f"{r['overdue_days']} дн.", 11, T.RED, bold=True).pack(side="right")
        if len(d["overdue"]) > 6:
            label(self.late_box, f"…и ещё {len(d['overdue']) - 6}", 10, T.MUTED).pack(anchor="w", pady=(4, 0))
        if not d["upcoming"]:
            label(self.next_box, "Запланированных турниров нет", 11, T.MUTED).pack(anchor="w", pady=4)
        for t in d["upcoming"]:
            row = tk.Frame(self.next_box, bg=T.PANEL)
            row.pack(fill="x", pady=3)
            label(row, f"{t['event_date']:%d.%m}  {t['game_title']}", 11, T.TEXT).pack(side="left")
            label(row, f"{t['participants']} из {t['max_participants']}", 11, T.MUTED).pack(side="right")


# ============================================================ выдача и возврат
class RentalsPage(TablePage):
    TITLE = "Выдача и возврат игр"
    SUBTITLE = "Записи об арендах. По умолчанию показаны игры, которые сейчас на руках (фильтр «Статус»)."
    HINT = "Двойной клик: принять возврат или изменить запись"
    TAGS = {"late": {"foreground": T.RED}, "done": {"foreground": T.MUTED}}

    def __init__(self, owner):
        super().__init__(owner)
        self.table.filters["status"] = {"На руках", "Просрочена"}

    def columns(self):
        return [
            num_col("rental_id", "№", 56),
            Col("member_name", "Участник", 170, stretch=True),
            Col("game_title", "Игра", 160, stretch=True),
            date_col("rental_date", "Выдана", 96),
            date_col("due_date", "Вернуть до", 100),
            date_col("return_date", "Возвращена", 104),
            Col("status", "Статус", 96, "center"),
            num_col("fine_amount", "Штраф, ₽", 84, fmt=lambda v: f"{v:g}"),
            Col("staff_short", "Выдал", 120),
        ]

    def row_tag(self, r):
        return "late" if r["status"] == "Просрочена" else "done" if r["status"] == "Возвращена" else None

    def load(self):
        return S.list_rentals(self.db)

    def build_toolbar(self):
        if not S.can(self.session, "rent"):
            return
        self.button("＋ Выдать игру", self.issue)
        self.button("Принять возврат", lambda: self.give_back(self.selected("аренду")), "ghost")
        self.button("Изменить", lambda: self.edit(self.selected("аренду")), "ghost")
        self.button("Удалить", lambda: self.delete(self.selected("аренду")), "danger")

    def open_row(self, row):
        if not S.can(self.session, "rent"):
            return
        if row["return_date"] is None:
            self.give_back(row)
        else:
            self.edit(row)

    # --- выдача
    def issue(self):
        ok, data = self.attempt(lambda: (S.list_members(self.db), S.list_copies(self.db, only_free=True)))
        if not ok:
            return
        members, copies = data

        def pick_member(dlg):
            m = pick_row(dlg, "Выбор участника", member_cols(), members,
                         "Фильтры по ID, тарифу, ФИО, телефону, email и дате регистрации — как в Excel")
            return (m["member_id"], f"№{m['member_id']} · {m['full_name']}", m) if m else None

        def pick_copy(dlg):
            if not copies:
                messagebox.showinfo("Нет свободных копий", "Все копии сейчас на руках.", parent=dlg)
                return None
            c = pick_row(dlg, "Выбор копии игры", copy_pick_cols(), copies,
                         "Показаны только копии, которые стоят на полке. Фильтры — по ID, игре, шкафу, полке, ряду")
            return (c["copy_id"], f"№{c['copy_id']} · {c['title']}  ({c['place']})", c) if c else None

        def on_pick(dlg, key, value, m):
            if key != "member":
                return
            sub = m["sub"]
            if not sub["active"]:
                dlg.set_note("Подписка истекла — игру выдать нельзя.", T.RED)
                return
            dlg.set_value("due_date", sub["end_date"])
            full = m["free_slots"] <= 0
            dlg.set_note(f"Тариф «{sub['plan_name']}»  ·  на руках {m['on_hands']} из {sub['max_rentals']}"
                         + ("  ·  лимит исчерпан!" if full else "") + f"  ·  подписка до {sub['end_date']:%d.%m.%Y}",
                         T.RED if full else T.GREEN)

        FormDialog(
            self, "Выдача игры",
            [Field("member", "Участник", "pick", pick=pick_member),
             Field("copy", "Копия игры", "pick", pick=pick_copy),
             Field("due_date", "Вернуть до", "date",
                   hint="Подставляется по тарифу: до конца подписки. Позже окончания подписки выдать нельзя.")],
            lambda v, d: S.issue_rental(self.db, self.session, v["member"], v["copy"], v["due_date"]),
            submit="Выдать", subtitle=f"Выдаёт: {self.session.full_name}", on_done=self.refresh, on_pick=on_pick, width=520)

    # --- возврат / правка / удаление
    def give_back(self, row):
        if row is None:
            return
        if row["return_date"] is not None:
            messagebox.showinfo("Уже возвращена", "Эта игра уже возвращена. Используйте «Изменить».", parent=self)
            return
        today = dt.date.today()
        fine = S.suggested_fine(row["due_date"], today)
        info = f"{row['member_name']}  ·  {row['game_title']}\nВыдана {row['rental_date']:%d.%m.%Y}, срок {row['due_date']:%d.%m.%Y}"
        if row["overdue_days"]:
            info += f"\nПросрочка: {row['overdue_days']} дн."
        FormDialog(
            self, "Приём возврата",
            [Field("return_date", "Дата возврата", "date", today),
             Field("fine", "Штраф, ₽", "float", fine, required=False,
                   hint=("Рассчитано по ставке из config.FINE_PER_DAY; можно изменить." if fine
                         else "Пусто или 0 — без штрафа."))],
            lambda v, d: S.return_rental(self.db, row["rental_id"], v["return_date"], v["fine"]),
            submit="Принять", subtitle=info, on_done=self.refresh)

    def edit(self, row):
        if row is None:
            return
        FormDialog(
            self, f"Аренда № {row['rental_id']}",
            [Field("due_date", "Вернуть до", "date", row["due_date"]),
             Field("return_date", "Дата возврата", "date", row["return_date"], required=False,
                   hint="Пусто — игра ещё на руках. Копия сама встанет «на полку» или «на руки»."),
             Field("fine", "Штраф, ₽", "float", row["fine_amount"], required=False)],
            lambda v, d: S.update_rental(self.db, row["rental_id"], v["due_date"], v["return_date"], v["fine"]),
            subtitle=f"{row['member_name']}  ·  {row['game_title']}\nВыдана {row['rental_date']:%d.%m.%Y}  ·  выдал: {row['staff_short']}",
            on_done=self.refresh)

    def delete(self, row):
        if row is None:
            return
        extra = "\nИгра вернётся на полку." if row["return_date"] is None else ""
        if self.ask_delete("Удаление записи", f"Удалить запись № {row['rental_id']} "
                           f"({row['member_name']} — {row['game_title']})?{extra}"):
            if self.attempt(S.delete_rental, self.db, row["rental_id"])[0]:
                self.refresh()


# ============================================================ участники (просмотр)
class MembersPage(TablePage):
    TITLE = "Участники клуба"
    SUBTITLE = "Вся информация об участниках и их подписках."
    HINT = "Двойной клик — карточка участника"
    TAGS = {"expired": {"foreground": T.EMBER}}

    def columns(self):
        cols = member_cols()
        cols.insert(6, date_col("sub_until", "Подписка до", 112))
        return cols

    def row_tag(self, r):
        return None if r["sub"]["active"] else "expired"

    def load(self):
        return S.list_members(self.db)

    def build_toolbar(self):
        self.button("Карточка участника", lambda: self.open_row(self.selected("участника")), "ghost")

    def open_row(self, row):
        if row is None:
            return
        ok, data = self.attempt(lambda: (S.list_rentals(self.db, member_id=row["member_id"]),
                                         services.get_member_tournaments(self.db, row["member_id"])))
        if ok:
            MemberDialog(self.o, row, *data)


# ============================================================ игры
class GamesPage(TablePage):
    TITLE = "Игры"
    SUBTITLE = "Все настольные игры клуба: добавление, изменение и удаление."
    HINT = "Двойной клик — карточка игры"

    def columns(self):
        return [
            num_col("game_id", "ID", 52),
            Col("title", "Название", 170, stretch=True),
            Col("publisher", "Издатель", 120, stretch=True),
            num_col("min_players", "Игроков от", 100),
            num_col("max_players", "до", 56),
            num_col("avg_duration_min", "Время, мин", 100),
            stars_col(width=100),
            num_col("copies_total", "Копий", 70),
            num_col("copies", "Свободно", 84),
        ]

    def load(self):
        return S.list_games(self.db)

    def build_toolbar(self):
        if S.can(self.session, "games"):
            self.button("＋ Добавить игру", lambda: self.form(None))
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def open_row(self, row):
        GameDialog(self.o, row)

    def edit(self):
        g = self.selected("игру")
        if g:
            self.form(g)

    def form(self, g):
        FormDialog(
            self, "Новая игра" if g is None else "Изменение игры",
            [Field("title", "Название", "text", g and g["title"]),
             Field("publisher", "Издатель", "text", g and (None if g["publisher"] == "—" else g["publisher"]), required=False),
             Field("min_players", "Игроков от", "int", g and g["min_players"]),
             Field("max_players", "Игроков до", "int", g and g["max_players"]),
             Field("avg_duration_min", "Среднее время партии, мин", "int", g and g["avg_duration_min"], required=False),
             Field("complexity", "Сложность", "combo", g["complexity"] if g else 2,
                   options=[(i, f"{i} из 5   {stars(i)}") for i in range(1, 6)])],
            lambda v, d: S.save_game(self.db, g["game_id"] if g else None, v), on_done=self.refresh)

    def delete(self):
        g = self.selected("игру")
        if g and self.ask_delete("Удаление игры", f"Удалить игру «{g['title']}»?"):
            if self.attempt(S.delete_game, self.db, g["game_id"])[0]:
                self.refresh()


# ============================================================ копии и полки
class CopiesPage(TablePage):
    TITLE = "Копии игр"
    SUBTITLE = "Каждая копия и её место: шкаф, полка, ряд. Копии можно добавлять, перемещать и удалять."
    HINT = "Двойной клик — где стоит копия (схема шкафа)"
    TAGS = {"rented": {"foreground": T.EMBER}}

    def columns(self):
        return [
            num_col("copy_id", "ID", 56),
            Col("title", "Игра", 170, stretch=True),
            Col("bookcase", "Шкаф", 70, "center"),
            num_col("shelf_number", "Полка", 70),
            num_col("row_no", "Ряд", 60),
            Col("cond_text", "Состояние", 106, "center"),
            date_col("purchase_date", "Куплена", 100),
            Col("status", "Статус", 90, "center"),
            Col("holder_name", "У кого на руках", 150, stretch=True),
        ]

    def row_tag(self, r):
        return None if r["on_shelf"] else "rented"

    def load(self):
        return S.list_copies(self.db)

    def build_toolbar(self):
        if S.can(self.session, "games"):
            self.button("＋ Добавить копию", lambda: self.form(None))
            self.button("Изменить / переместить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def open_row(self, row):
        CopyDialog(self.o, row, on_edit=self.form if S.can(self.session, "games") else None)

    def edit(self):
        c = self.selected("копию")
        if c:
            self.form(c)

    def form(self, copy):
        ok, data = self.attempt(lambda: (S.list_shelves(self.db), S.list_games(self.db)))
        if not ok:
            return
        shelves, games = data

        def opts(key):
            return [(v, str(v)) for v in sorted({s[key] for s in shelves})]

        def pick_game(dlg):
            g = pick_row(dlg, "Выбор игры", game_pick_cols(), games)
            return (g["game_id"], g["title"], g) if g else None

        def on_save(v, dlg):
            shelf_id = S.find_shelf(shelves, v["bookcase"], v["shelf"], v["row"])
            busy = [o for o in S.shelf_occupants(self.db, shelf_id) if not copy or o["copy_id"] != copy["copy_id"]]
            if busy and not dlg.confirm("Ячейка занята", "В этой ячейке уже стоит: "
                                        + ", ".join(f"№{o['copy_id']} {o['title']}" for o in busy)
                                        + ".\n\nВсё равно поставить сюда?"):
                return False
            S.save_copy(self.db, copy["copy_id"] if copy else None,
                        dict(game_id=v["game"], shelf_id=shelf_id, condition_status=v["condition"],
                             purchase_date=v["purchase_date"]))

        FormDialog(
            self, "Новая копия" if copy is None else f"Копия № {copy['copy_id']}",
            [Field("game", "Игра", "pick", (copy["game_id"], copy["title"]) if copy else None, pick=pick_game),
             Field("bookcase", "Шкаф", "combo", copy and copy["bookcase"], options=opts("bookcase")),
             Field("shelf", "Полка", "combo", copy and copy["shelf_number"], options=opts("shelf_number")),
             Field("row", "Ряд", "combo", copy and copy["row_no"], options=opts("row_no")),
             Field("condition", "Состояние", "combo", copy["condition_status"] if copy else "new",
                   options=[(c, services.COND_SINGLE[c].capitalize()) for c in services.COND_ORDER]),
             Field("purchase_date", "Дата покупки", "date", copy["purchase_date"] if copy else dt.date.today())],
            on_save, on_done=self.refresh,
            subtitle="Чтобы переместить копию — выберите другой шкаф / полку / ряд." if copy else "")

    def delete(self):
        c = self.selected("копию")
        if c is None:
            return
        ok, n = self.attempt(S.copy_history_count, self.db, c["copy_id"])
        if not ok:
            return
        text = f"Удалить копию № {c['copy_id']} ({c['title']})?"
        if n:
            text += f"\n\nУ копии есть история аренд ({n} зап.) — она будет удалена вместе с ней."
        if self.ask_delete("Удаление копии", text):
            if self.attempt(S.delete_copy, self.db, c["copy_id"], n > 0)[0]:
                self.refresh()


# ============================================================ турниры
class TournamentsPage(TablePage):
    TITLE = "Турниры"
    SUBTITLE = "Создание турниров, запись участников и назначение мест."
    HINT = "Двойной клик — участники и места"
    TAGS = {"soon": {"foreground": T.GOLD_HI}}

    def columns(self):
        return [
            num_col("tournament_id", "ID", 52),
            Col("game_title", "Игра", 170, stretch=True),
            date_col("event_date", "Дата", 100),
            Col("location", "Расположение", 170, stretch=True, display=lambda r: r["location"] or "—"),
            num_col("max_participants", "Мест", 70),
            num_col("participants", "Записано", 90),
            Col("status", "Статус", 100, "center"),
        ]

    def row_tag(self, r):
        return "soon" if r["status"] == "Предстоит" else None

    def load(self):
        return S.list_tournaments(self.db)

    def build_toolbar(self):
        if S.can(self.session, "tournaments"):
            self.button("＋ Новый турнир", lambda: self.form(None))
            self.button("Участники и места", lambda: self.open_row(self.selected("турнир")))
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")
        else:
            self.button("Участники", lambda: self.open_row(self.selected("турнир")), "ghost")

    def open_row(self, row):
        if row is None:
            return
        ok, people = self.attempt(S.list_participants, self.db, row["tournament_id"])
        if ok:
            ParticipantsDialog(self.o, self.db, row, people, editable=S.can(self.session, "tournaments"),
                               on_close=self.refresh)

    def edit(self):
        t = self.selected("турнир")
        if t:
            self.form(t)

    def form(self, t):
        ok, games = self.attempt(S.list_games, self.db)
        if not ok:
            return

        def pick_game(dlg):
            g = pick_row(dlg, "Выбор игры", game_pick_cols(), games)
            return (g["game_id"], g["title"], g) if g else None

        FormDialog(
            self, "Новый турнир" if t is None else f"Турнир № {t['tournament_id']}",
            [Field("game", "Игра", "pick", (t["game_id"], t["game_title"]) if t else None, pick=pick_game),
             Field("event_date", "Дата", "date", t["event_date"] if t else dt.date.today() + dt.timedelta(days=14)),
             Field("location", "Расположение", "text", t and t["location"], required=False,
                   hint="Например: «Клуб, зал 1»"),
             Field("max_participants", "Максимум участников", "int", t["max_participants"] if t else 8)],
            lambda v, d: S.save_tournament(self.db, t["tournament_id"] if t else None,
                                           dict(game_id=v["game"], event_date=v["event_date"],
                                                location=v["location"], max_participants=v["max_participants"])),
            on_done=self.refresh)

    def delete(self):
        t = self.selected("турнир")
        if t is None:
            return
        text = f"Удалить турнир № {t['tournament_id']} ({t['game_title']}, {t['event_date']:%d.%m.%Y})?"
        if t["participants"]:
            text += f"\n\nЗаписанные участники ({t['participants']}) и их места тоже будут удалены."
        if self.ask_delete("Удаление турнира", text):
            if self.attempt(S.delete_tournament, self.db, t["tournament_id"])[0]:
                self.refresh()


# ============================================================ тарифные планы
class PlansPage(TablePage):
    TITLE = "Тарифные планы"
    SUBTITLE = "Цена, лимит игр на руках и срок действия подписки."
    HINT = "Лимит и срок тарифа применяются к подпискам сразу"

    def columns(self):
        return [
            num_col("plan_id", "ID", 56),
            Col("name", "Название", 170, stretch=True),
            num_col("price", "Цена, ₽", 100, fmt=lambda v: f"{v:g}"),
            num_col("max_active_rentals", "Макс. игр на руках", 160),
            num_col("duration_days", "Длительность, дн.", 150),
            num_col("members", "Участников", 110),
        ]

    def load(self):
        return S.list_plans(self.db)

    def open_row(self, row):
        if S.can(self.session, "plans"):
            self.form(row)

    def build_toolbar(self):
        if S.can(self.session, "plans"):
            self.button("＋ Новый тариф", lambda: self.form(None))
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def edit(self):
        p = self.selected("тариф")
        if p:
            self.form(p)

    def form(self, p):
        FormDialog(
            self, "Новый тариф" if p is None else f"Тариф «{p['name']}»",
            [Field("name", "Название", "text", p and p["name"]),
             Field("price", "Цена, ₽", "float", p and p["price"]),
             Field("max_active_rentals", "Максимум игр на руках", "int", p and p["max_active_rentals"]),
             Field("duration_days", "Длительность подписки, дней", "int", p and p["duration_days"])],
            lambda v, d: S.save_plan(self.db, p["plan_id"] if p else None, v), on_done=self.refresh,
            subtitle=f"Тариф сейчас у участников: {p['members']}" if p else "")

    def delete(self):
        p = self.selected("тариф")
        if p and self.ask_delete("Удаление тарифа", f"Удалить тариф «{p['name']}»?"):
            if self.attempt(S.delete_plan, self.db, p["plan_id"])[0]:
                self.refresh()


# ============================================================ персонал (просмотр)
class StaffListPage(TablePage):
    TITLE = "Персонал"
    SUBTITLE = "Сотрудники клуба."

    def columns(self):
        return [num_col("staff_id", "ID", 56), Col("full_name", "ФИО", 240, stretch=True),
                Col("position", "Должность", 200, stretch=True), date_col("hire_date", "Принят", 110)]

    def load(self):
        return S.list_staff(self.db)
