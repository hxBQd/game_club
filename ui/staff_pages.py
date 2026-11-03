"""Страницы рабочего места персонала.
Права аренд — permissions.rent_mode (стажёр: с подтверждением). Игры, категории и копии вынесены в
ui/catalog_pages.py (права — permissions.can). Турниры — по permissions (tournaments_edit, participants_edit; A6).
Тарифы — permissions.plans_edit (A7). Все страницы теперь работают по permissions; ROLE_CAPS удалён."""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox

import config
import permissions
import services
import staff_services as S
from db import DatabaseError
from ui import theme as T
from ui.confirm import ask_staff_confirmation
from ui.forms import Field, FormDialog, pick_row
from ui.staff_cols import copy_pick_cols, date_col, fill_col, game_pick_cols, member_cols, num_col
from ui.staff_dialogs import MemberDialog, ParticipantsDialog
from ui.widgets import Btn, Col, FilterableTable, Tile, card, divider, label, page_header


# ============================================================ основа страниц с таблицей
def _money(v) -> str:
    """450.0 -> «450», 12.5 -> «12.5», 1999.99 -> «1999.99» (без обрезки до 6 цифр, как делал «:g»)."""
    return f"{v:.2f}".rstrip("0").rstrip(".") if v else "0"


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
        if permissions.rent_mode(owner.session, "create"):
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
            num_col("fine_amount", "Штраф, ₽", 84, fmt=lambda v: f"{_money(v)}"),
            Col("staff_short", "Выдал", 120),
        ]

    def row_tag(self, r):
        return "late" if r["status"] == "Просрочена" else "done" if r["status"] == "Возвращена" else None

    def load(self):
        return S.list_rentals(self.db)

    def build_toolbar(self):
        if permissions.rent_mode(self.session, "create"):
            self.button("＋ Выдать игру", self.issue)
        if permissions.rent_mode(self.session, "return"):
            self.button("Принять возврат", lambda: self.give_back(self.selected("аренду")), "ghost")
        if permissions.rent_mode(self.session, "edit"):
            self.button("Изменить", lambda: self.edit(self.selected("аренду")), "ghost")
            self.button("Удалить", lambda: self.delete(self.selected("аренду")), "danger")
        if "confirm" in {permissions.rent_mode(self.session, op) for op in ("create", "return", "edit")}:
            label(self.toolbar, "Каждое действие подтверждает директор или менеджер (его логин и пароль).",
                  10, T.MUTED).pack(side="left", padx=(8, 0))

    def open_row(self, row):
        if row["return_date"] is None and permissions.rent_mode(self.session, "return"):
            self.give_back(row)
        elif permissions.rent_mode(self.session, "edit"):
            self.edit(row)

    def _confirm(self, op: str, parent, what: str):
        """Возвращает (можно_продолжать, confirmed_by). Директору/менеджеру — (True, None);
        стажёру — окно логина и пароля директора/менеджера."""
        mode = permissions.rent_mode(self.session, op)
        if mode == "direct":
            return True, None
        if mode == "confirm":
            sid = ask_staff_confirmation(parent, self.db, self.session, what)
            return sid is not None, sid
        return False, None

    # --- выдача
    def issue(self):
        ok, data = self.attempt(lambda: (S.list_members(self.db), S.list_copies(self.db, rentable=True)))
        if not ok:
            return
        members, copies = data

        def pick_member(dlg):
            m = pick_row(dlg, "Выбор участника", member_cols(), members,
                         "Только просмотр. Фильтры по ID, тарифу, ФИО, телефону, email и дате регистрации — как в Excel")
            return (m["member_id"], f"№{m['member_id']} · {m['full_name']}", m) if m else None

        def pick_copy(dlg):
            if not copies:
                messagebox.showinfo("Нет свободных копий", "Нет копий, которые можно выдать: все на руках или повреждены.", parent=dlg)
                return None
            c = pick_row(dlg, "Выбор копии игры", copy_pick_cols(), copies,
                         "Только просмотр: копии на полке, кроме повреждённых. Размещение — шкаф, полка, ряд")
            return (c["copy_id"], f"№{c['copy_id']} · {c['title']}  ({c['place']})", c) if c else None

        def on_pick(dlg, key, value, m):
            if key != "member":
                return
            sub = m["sub"]
            if m["plan_id"] is None:
                dlg.set_note("У участника нет тарифа — игру выдать нельзя.", T.RED)
                return
            if not sub["active"]:
                dlg.set_note("Подписка истекла — игру выдать нельзя.", T.RED)
                return
            dlg.set_value("due_date", S.default_due_date(m))
            full = m["free_slots"] <= 0
            dlg.set_note(f"Тариф «{sub['plan_name']}»  ·  на руках {m['on_hands']} из {sub['max_rentals']}"
                         + ("  ·  лимит исчерпан!" if full else "")
                         + (f"  ·  срок аренды до {m['max_days']} дн." if m["max_days"] else "")
                         + f"  ·  подписка до {sub['end_date']:%d.%m.%Y}",
                         T.RED if full else T.GREEN)

        def save(v, dlg):
            S.check_issue(self.db, v["member"], v["copy"], v["due_date"])        # правила — до запроса подтверждения
            m, c = dlg.payload["member"], dlg.payload["copy"]
            go, by = self._confirm("create", dlg, f"Выдать «{c['title']}» (копия № {c['copy_id']}) участнику "
                                                  f"{m['full_name']} до {v['due_date']:%d.%m.%Y}.")
            if not go:
                return False
            S.issue_rental(self.db, self.session, v["member"], v["copy"], v["due_date"], confirmed_by=by)

        FormDialog(
            self, "Выдача игры",
            [Field("member", "Участник", "pick", pick=pick_member),
             Field("copy", "Копия игры", "pick", pick=pick_copy),
             Field("due_date", "Вернуть до", "date",
                   hint="Подставляется по тарифу: не больше «срока аренды» тарифа и не позже конца подписки.")],
            save, submit="Выдать", subtitle=f"Выдаёт: {self.session.full_name}", on_done=self.refresh,
            on_pick=on_pick, width=520)

    # --- возврат / правка / удаление
    def give_back(self, row):
        if row is None:
            return
        if row["return_date"] is not None:
            messagebox.showinfo("Уже возвращена", "Эта игра уже возвращена. Используйте «Изменить».", parent=self)
            return
        ok, info = self.attempt(S.check_return, self.db, row["rental_id"], dt.date.today())
        if not ok:
            return
        text = f"{row['member_name']}  ·  {row['game_title']}\nВыдана {row['rental_date']:%d.%m.%Y}, срок {row['due_date']:%d.%m.%Y}"
        warn = ""
        if info["overdue_days"]:
            text += f"\nПросрочка: {info['overdue_days']} дн. × {_money(info['rate'])} ₽ = {_money(info['fine'])} ₽ (при возврате сегодня)"
            if info["rate_source"] == "config":
                warn = ("У участника нет тарифа (подписка истекла) — ставка штрафа неизвестна, "
                        f"взята из config.FINE_PER_DAY = {_money(info['rate'])} ₽/день.")

        def save(v, dlg):
            chk = S.check_return(self.db, row["rental_id"], v["return_date"])
            if chk["overdue_days"] and chk["rate_source"] == "config" and chk["rate"] == 0:
                if not dlg.confirm("Штраф не рассчитан",
                                   f"Игра просрочена на {chk['overdue_days']} дн., но ставка штрафа неизвестна "
                                   "(у участника нет тарифа, а config.FINE_PER_DAY = 0).\n\nПринять возврат без штрафа?"):
                    return False
            go, by = self._confirm("return", dlg, f"Принять «{row['game_title']}» от {row['member_name']}, "
                                                  f"дата возврата {v['return_date']:%d.%m.%Y}. Штраф: {_money(chk['fine'])} ₽.")
            if not go:
                return False
            fine = S.return_rental(self.db, self.session, row["rental_id"], v["return_date"], confirmed_by=by)
            if fine:
                messagebox.showinfo("Возврат принят", f"Начислен штраф: {_money(fine)} ₽ "
                                    f"({chk['overdue_days']} дн. × {_money(chk['rate'])} ₽).", parent=dlg)

        dlg = FormDialog(
            self, "Приём возврата",
            [Field("return_date", "Дата возврата", "date", dt.date.today(),
                   hint="Штраф считается автоматически: дни просрочки × ставка тарифа участника.")],
            save, submit="Принять", subtitle=text, on_done=self.refresh)
        if warn:
            dlg.set_note(warn, T.RED)

    def edit(self, row):
        if row is None:
            return

        def save(v, dlg):
            fine = S.check_update_rental(self.db, row["rental_id"], v["due_date"], v["return_date"])
            ret = f"{v['return_date']:%d.%m.%Y}" if v["return_date"] else "ещё на руках"
            go, by = self._confirm("edit", dlg, f"Изменить запись аренды № {row['rental_id']} "
                                                f"({row['member_name']} — {row['game_title']}): срок {v['due_date']:%d.%m.%Y}, "
                                                f"возврат: {ret}. Штраф после правки: {_money(fine)} ₽.")
            if not go:
                return False
            S.update_rental(self.db, self.session, row["rental_id"], v["due_date"], v["return_date"], confirmed_by=by)

        FormDialog(
            self, f"Аренда № {row['rental_id']}",
            [Field("due_date", "Вернуть до", "date", row["due_date"]),
             Field("return_date", "Дата возврата", "date", row["return_date"], required=False,
                   hint="Пусто — игра ещё на руках. Копия сама встанет «на полку» или «на руки». "
                        "Штраф пересчитывается автоматически, если меняются даты.")],
            save, subtitle=f"{row['member_name']}  ·  {row['game_title']}\nВыдана {row['rental_date']:%d.%m.%Y}  ·  "
                           f"выдал: {row['staff_short']}  ·  штраф сейчас: {_money(row['fine_amount'])} ₽",
            on_done=self.refresh)

    def delete(self, row):
        if row is None:
            return
        extra = "\nИгра вернётся на полку." if row["return_date"] is None else ""
        if not self.ask_delete("Удаление записи", f"Удалить запись № {row['rental_id']} "
                                                  f"({row['member_name']} — {row['game_title']})?{extra}"):
            return
        go, by = self._confirm("edit", self, f"Удалить запись аренды № {row['rental_id']} "
                                             f"({row['member_name']} — {row['game_title']}).")
        if go and self.attempt(S.delete_rental, self.db, self.session, row["rental_id"], confirmed_by=by)[0]:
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


# ============================================================ турниры
class TournamentsPage(TablePage):
    TITLE = "Турниры"
    SUBTITLE = "Создание турниров, запись участников и назначение мест."
    HINT = "Двойной клик — участники и места · оранжевым — предстоящие турниры без свободных мест"
    TAGS = {"soon": {"foreground": T.GOLD_HI}, "full": {"foreground": T.EMBER}}

    def columns(self):
        return [
            num_col("tournament_id", "ID", 52),
            Col("game_title", "Игра", 170, stretch=True),
            date_col("event_date", "Дата", 100),
            Col("location", "Расположение", 170, stretch=True, display=lambda r: r["location"] or "—"),
            fill_col("participants", "max_participants", "Записано / мест", 130),
            Col("status", "Статус", 100, "center"),
        ]

    def row_tag(self, r):
        if r["status"] != "Предстоит":
            return None
        return "full" if r["is_full"] else "soon"

    def load(self):
        return S.list_tournaments(self.db)

    def build_toolbar(self):
        can = permissions.can
        if can(self.session, "tournaments_edit"):
            self.button("＋ Новый турнир", lambda: self.form(None))
        if can(self.session, "participants_edit"):
            self.button("Участники и места", lambda: self.open_row(self.selected("турнир")))
        else:
            self.button("Участники", lambda: self.open_row(self.selected("турнир")), "ghost")
        if can(self.session, "tournaments_edit"):
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def open_row(self, row):
        if row is None:
            return
        ok, people = self.attempt(S.list_participants, self.db, row["tournament_id"])
        if ok:
            ParticipantsDialog(self.o, self.db, self.session, row, people,
                               editable=permissions.can(self.session, "participants_edit"), on_close=self.refresh)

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
             Field("max_participants", "Максимум участников", "int", t["max_participants"] if t else 8,
                   hint=f"Сейчас записано: {t['participants']}. Меньше этого числа поставить нельзя." if t else "")],
            lambda v, d: S.save_tournament(self.db, self.session, t["tournament_id"] if t else None,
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
            if self.attempt(S.delete_tournament, self.db, self.session, t["tournament_id"])[0]:
                self.refresh()


# ============================================================ тарифные планы
class PlansPage(TablePage):
    TITLE = "Тарифные планы"
    SUBTITLE = "Цена, лимит игр, срок подписки, максимальный срок аренды и штраф за просрочку."
    HINT = "Изменения лимита, срока и штрафа действуют на участников тарифа сразу"

    def columns(self):
        return [
            num_col("plan_id", "ID", 56),
            Col("name", "Название", 150, stretch=True),
            num_col("price", "Цена, ₽", 90, fmt=_money),
            num_col("max_active_rentals", "Игр на руках", 110),
            num_col("duration_days", "Подписка, дн.", 110),
            num_col("max_days_for_rent", "Срок аренды, дн.", 130),
            num_col("fine_per_day", "Штраф в день, ₽", 130, fmt=_money),
            num_col("members", "Участников", 100),
        ]

    def load(self):
        return S.list_plans(self.db)

    def _can_edit(self) -> bool:
        return permissions.can(self.session, "plans_edit")

    def open_row(self, row):
        if row is not None and self._can_edit():
            self.form(row)

    def build_toolbar(self):
        if self._can_edit():
            self.button("＋ Новый тариф", lambda: self.form(None))
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def edit(self):
        p = self.selected("тариф")
        if p:
            self.form(p)

    def form(self, p):
        plan_id = p["plan_id"] if p else None

        def save(v, dlg):
            allow = False
            if plan_id is not None:
                imp = S.plan_impact(self.db, plan_id, v)              # сначала правила, потом вопрос
                notes = []
                if imp["expiring"]:
                    n = imp["expiring"]
                    notes.append(f"• подписка закончится сразу у {n} {services.plural(n, S._PLAN_NOUN)}"
                                 + (" — при следующем запуске приложения тариф у них будет обнулён"
                                    if config.NULLIFY_EXPIRED_PLANS else ""))
                if imp["over_limit"]:
                    n = imp["over_limit"]
                    notes.append(f"• у {n} {services.plural(n, S._PLAN_NOUN)} на руках больше игр, чем разрешит новый "
                                 "лимит: игры останутся у них, новые выдать нельзя до возврата")
                if notes:
                    if not dlg.confirm("Изменение затронет участников", "\n".join(notes) + "\n\nСохранить тариф?"):
                        return False
                    allow = True
            S.save_plan(self.db, self.session, plan_id, v, allow_expire=allow)

        FormDialog(
            self, "Новый тариф" if p is None else f"Тариф «{p['name']}»",
            [Field("name", "Название", "text", p and p["name"]),
             Field("price", "Цена, ₽", "float", p and p["price"]),
             Field("max_active_rentals", "Максимум игр на руках", "int", p and p["max_active_rentals"]),
             Field("duration_days", "Длительность подписки, дней", "int", p and p["duration_days"]),
             Field("max_days_for_rent", "Максимальный срок аренды, дней", "int", p and p["max_days_for_rent"],
                   hint="Не больше длительности подписки: дольше игру на руки не выдадут."),
             Field("fine_per_day", "Штраф за день просрочки, ₽", "float", p["fine_per_day"] if p else 0,
                   hint="0 — без штрафа. Считается по тарифу участника при возврате.")],
            save, on_done=self.refresh, width=520,
            subtitle=f"Сейчас этот тариф у участников: {p['members']}" if p else "")

    def delete(self):
        p = self.selected("тариф")
        if p is None:
            return
        # у тарифа с участниками подтверждение не спрашиваем: сервис сразу объяснит, почему нельзя
        if not p["members"] and not self.ask_delete("Удаление тарифа", f"Удалить тариф «{p['name']}»?"):
            return
        if self.attempt(S.delete_plan, self.db, self.session, p["plan_id"])[0]:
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
