"""Страницы каталога: игры, категории игр, копии на полках (размещение).

Права — permissions.can (games_edit, categories_edit,
copies_edit, shelves_edit); те же права
проверяются и внутри staff_services (R3), здесь они только решают,
 какие кнопки показать.
Роли без этих прав (manager, manager_tournaments, intern) видят таблицы
 и карточки, но не кнопки правки.
"""

from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox

import permissions
import services
import staff_services as S
from ui import theme as T
from ui.dialogs import GameDialog
from ui.forms import Field, FormDialog, ModalDialog, pick_row
from ui.staff_cols import date_col, game_pick_cols, num_col, stars_col
from ui.staff_dialogs import CopyDialog
from ui.staff_pages import TablePage
from ui.widgets import Btn, Col, divider, label, stars


# ============================================================
# выбор нескольких категорий
class CategoryMultiDialog(ModalDialog):
    """Флажки по категориям. После закрытия: self.result
    — список category_id (может быть пустым) или None (отмена)."""

    def __init__(self, parent, categories: list[dict], selected: set[int]):
        super().__init__(parent, "Категории игры")
        self.result = None
        self.categories = categories
        self.vars = {
            c["category_id"]: tk.BooleanVar(value=c["category_id"] in selected)
            for c in categories
        }
        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=24)
        body.pack()
        label(body, "Категории игры", 20, T.GOLD, head=True, bold=True).pack(anchor="w")
        label(
            body, "Отметьте подходящие. Можно не выбирать ни одной.", 10, T.MUTED
        ).pack(anchor="w", pady=(3, 0))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(10, 8))
        grid = tk.Frame(body, bg=T.PANEL)
        grid.pack(anchor="w")
        half = (len(categories) + 1) // 2
        for i, c in enumerate(categories):
            tk.Checkbutton(
                grid,
                text=c["name"],
                variable=self.vars[c["category_id"]],
                bg=T.PANEL,
                fg=T.TEXT,
                selectcolor=T.PANEL_HI,
                activebackground=T.PANEL_HI,
                activeforeground=T.GOLD,
                font=T.F(11),
                anchor="w",
                highlightthickness=0,
                bd=0,
                padx=6,
                width=18,
            ).grid(row=i % half, column=i // half, sticky="w", ipady=2)
        btns = tk.Frame(body, bg=T.PANEL)
        btns.pack(fill="x", pady=(16, 0))
        Btn(btns, "Готово", self._ok).pack(side="left")
        Btn(btns, "Отмена", self.destroy, kind="ghost").pack(side="left", padx=10)
        self.bind("<Return>", lambda e: self._ok())
        self.show()

    def _ok(self):
        self.result = [
            c["category_id"]
            for c in self.categories
            if self.vars[c["category_id"]].get()
        ]
        self.destroy()


# ============================================================ игры
class GamesPage(TablePage):
    TITLE = "Игры"
    SUBTITLE = "Все настольные игры клуба и их категории."
    HINT = "Двойной клик — карточка игры"

    def columns(self):
        return [
            num_col("game_id", "ID", 52),
            Col("title", "Название", 170, stretch=True),
            Col("publisher", "Издатель", 120, stretch=True),
            Col(
                "categories_text",
                "Категории",
                190,
                stretch=True,
                tokens=lambda r: set(r["category_names"]) or {"—"},
            ),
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
        if permissions.can(self.session, "games_edit"):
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
        ok, cats = self.attempt(S.list_categories, self.db)
        if not ok:
            return
        names = {c["category_id"]: c["name"] for c in cats}

        def pick_categories(dlg):
            if not cats:
                messagebox.showinfo(
                    "Нет категорий",
                    "В базе пока нет ни одной категории. "
                    "Создайте их в разделе «Категории игр».",
                    parent=dlg,
                )
                return None
            d = CategoryMultiDialog(dlg, cats, set(dlg.picked.get("categories") or []))
            dlg.wait_window(d)
            if d.result is None:
                return None
            return d.result, ", ".join(names[i] for i in d.result) or "—", None

        cur = [i for i in (g["category_ids"] if g else []) if i in names]
        default_cats = (cur, ", ".join(names[i] for i in cur) or "—") if g else None

        def on_save(v, dlg):
            S.save_game(
                self.db,
                self.session,
                g["game_id"] if g else None,
                dict(v, category_ids=v["categories"] or []),
            )

        FormDialog(
            self,
            "Новая игра" if g is None else "Изменение игры",
            [
                Field("title", "Название", "text", g and g["title"]),
                Field(
                    "publisher",
                    "Издатель",
                    "text",
                    g and (None if g["publisher"] == "—" else g["publisher"]),
                    required=False,
                ),
                Field("min_players", "Игроков от", "int", g and g["min_players"]),
                Field("max_players", "Игроков до", "int", g and g["max_players"]),
                Field(
                    "avg_duration_min",
                    "Среднее время партии, мин",
                    "int",
                    g and g["avg_duration_min"],
                    required=False,
                ),
                Field(
                    "complexity",
                    "Сложность",
                    "combo",
                    g["complexity"] if g else 2,
                    options=[(i, f"{i} из 5   {stars(i)}") for i in range(1, 6)],
                ),
                Field(
                    "categories",
                    "Категории",
                    "pick",
                    default_cats,
                    required=False,
                    pick=pick_categories,
                    hint="Необязательно. Список категорий ведётся в разделе «Категории игр».",
                ),
            ],
            on_save,
            on_done=self.refresh,
        )

    def delete(self):
        g = self.selected("игру")
        if g is None:
            return
        extra = (
            f"\n\nС игрой будут сняты категории: {g['categories_text']}."
            if g["category_names"]
            else ""
        )
        if self.ask_delete("Удаление игры", f"Удалить игру «{g['title']}»?{extra}"):
            if self.attempt(S.delete_game, self.db, self.session, g["game_id"])[0]:
                self.refresh()


# ============================================================ категории
class CategoriesPage(TablePage):
    TITLE = "Категории игр"
    SUBTITLE = "Справочник категорий. Назначаются играм на странице «Игры» (одна игра — несколько категорий)."

    @property
    def HINT(self):
        return (
            "Двойной клик — изменить категорию"
            if permissions.can(self.session, "categories_edit")
            else "Только просмотр"
        )

    def columns(self):
        return [
            num_col("category_id", "ID", 56),
            Col("name", "Название", 260, stretch=True),
            num_col("games", "Игр в категории", 140),
        ]

    def load(self):
        return S.list_categories(self.db)

    def build_toolbar(self):
        if permissions.can(self.session, "categories_edit"):
            self.button("＋ Добавить категорию", lambda: self.form(None))
            self.button("Изменить", self.edit, "ghost")
            self.button("Удалить", self.delete, "danger")

    def open_row(self, row):
        if permissions.can(self.session, "categories_edit"):
            self.form(row)

    def edit(self):
        c = self.selected("категорию")
        if c:
            self.form(c)

    def form(self, c):
        FormDialog(
            self,
            "Новая категория" if c is None else "Изменение категории",
            [Field("name", "Название", "text", c and c["name"])],
            lambda v, d: S.save_category(
                self.db, self.session, c["category_id"] if c else None, v
            ),
            on_done=self.refresh,
            subtitle=f"Сейчас у игр: {c['games']}" if c else "",
        )

    def delete(self):
        c = self.selected("категорию")
        if c is None:
            return
        n = c["games"]
        text = f"Удалить категорию «{c['name']}»?"
        if n:
            text += (
                f"\n\nОна назначена {n} {services.plural(n, ('игре', 'играм', 'играм'))} — "
                "с этих игр категория будет снята. Сами игры останутся."
            )
        if self.ask_delete("Удаление категории", text):
            ok, removed = self.attempt(
                S.delete_category, self.db, self.session, c["category_id"], n > 0
            )
            if ok:
                self.refresh()


# ============================================================ копии и размещение
class CopiesPage(TablePage):
    TITLE = "Копии игр"
    SUBTITLE = "Каждая копия и её место: шкаф, полка, ряд."
    TAGS = {"rented": {"foreground": T.EMBER}}

    @property
    def HINT(self):
        return "Двойной клик — где стоит копия (схема шкафа)"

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

    # права: добавить/удалить — copies_edit; изменить/переместить — copies_edit или shelves_edit
    def _can_add(self):
        return permissions.can(self.session, "copies_edit")

    def _can_edit(self):
        return permissions.can(self.session, "copies_edit") or permissions.can(
            self.session, "shelves_edit"
        )

    def build_toolbar(self):
        if self._can_add():
            self.button("＋ Добавить копию", lambda: self.form(None))
        if self._can_edit():
            self.button("Изменить / переместить", self.edit, "ghost")
        if self._can_add():
            self.button("Удалить", self.delete, "danger")

    def open_row(self, row):
        CopyDialog(self.o, row, on_edit=self.form if self._can_edit() else None)

    def edit(self):
        c = self.selected("копию")
        if c:
            self.form(c)

    def form(self, copy):
        ok, data = self.attempt(
            lambda: (S.list_shelves(self.db), S.list_games(self.db))
        )
        if not ok:
            return
        shelves, games = data

        def opts(key):
            return [(v, str(v)) for v in sorted({s[key] for s in shelves})]

        def pick_game(dlg):
            g = pick_row(dlg, "Выбор игры", game_pick_cols(), games)
            return (g["game_id"], g["title"], g) if g else None

        def on_save(v, dlg):
            # размещение — только существующая ячейка сетки SHELVES (новые не создаются)
            shelf_id = S.find_shelf(shelves, v["bookcase"], v["shelf"], v["row"])
            moved = copy is None or shelf_id != copy["shelf_id"]
            busy = [
                o
                for o in S.shelf_occupants(self.db, shelf_id)
                if not copy or o["copy_id"] != copy["copy_id"]
            ]
            if (
                moved
                and busy
                and not dlg.confirm(
                    "Ячейка занята",
                    "В этой ячейке уже стоит: "
                    + ", ".join(f"№{o['copy_id']} {o['title']}" for o in busy)
                    + ".\n\nВсё равно поставить сюда?",
                )
            ):
                return False
            S.save_copy(
                self.db,
                self.session,
                copy["copy_id"] if copy else None,
                dict(
                    game_id=v["game"],
                    shelf_id=shelf_id,
                    condition_status=v["condition"],
                    purchase_date=v["purchase_date"],
                ),
            )

        sub = "Чтобы переместить копию — выберите другой шкаф / полку / ряд."
        if copy and not copy["on_shelf"]:
            sub += f"\nКопия сейчас на руках у «{copy['holder_name']}»: новое место — куда её вернуть."
        FormDialog(
            self,
            "Новая копия" if copy is None else f"Копия № {copy['copy_id']}",
            [
                Field(
                    "game",
                    "Игра",
                    "pick",
                    (copy["game_id"], copy["title"]) if copy else None,
                    pick=pick_game,
                ),
                Field(
                    "bookcase",
                    "Шкаф",
                    "combo",
                    copy and copy["bookcase"],
                    options=opts("bookcase"),
                ),
                Field(
                    "shelf",
                    "Полка",
                    "combo",
                    copy and copy["shelf_number"],
                    options=opts("shelf_number"),
                ),
                Field(
                    "row",
                    "Ряд",
                    "combo",
                    copy and copy["row_no"],
                    options=opts("row_no"),
                ),
                Field(
                    "condition",
                    "Состояние",
                    "combo",
                    copy["condition_status"] if copy else "new",
                    options=[
                        (c, services.COND_SINGLE[c].capitalize())
                        for c in services.COND_ORDER
                    ],
                ),
                Field(
                    "purchase_date",
                    "Дата покупки",
                    "date",
                    copy["purchase_date"] if copy else dt.date.today(),
                ),
            ],
            on_save,
            on_done=self.refresh,
            subtitle=sub if copy else "",
            width=520,
        )

    def delete(self):
        c = self.selected("копию")
        if c is None:
            return
        if c["holder"]:
            messagebox.showwarning(
                "Нельзя удалить",
                f"Копия № {c['copy_id']} («{c['title']}») сейчас на руках у участника «{c['holder_name']}».\n\n"
                "Удалить можно только копию, которая находится в клубе. Сначала примите возврат.",
                parent=self,
            )
            return
        ok, n = self.attempt(S.copy_history_count, self.db, c["copy_id"])
        if not ok:
            return
        text = f"Удалить копию № {c['copy_id']} ({c['title']})?"
        if n:
            ok, fines = self.attempt(S.copy_history_fines, self.db, c["copy_id"])
            if not ok:
                return
            word = services.plural(n, ("запись", "записи", "записей"))
            text += (
                f"\n\nУ копии есть история аренд: {n} {word}"
                + (f", штрафы в них на {fines:g} ₽" if fines else "")
                + ".\nОна будет безвозвратно удалена вместе с копией."
            )
        if not self.ask_delete("Удаление копии", text):
            return
        ok, removed = self.attempt(
            S.delete_copy, self.db, self.session, c["copy_id"], n > 0
        )
        if ok:
            if removed:
                word = services.plural(removed, ("запись", "записи", "записей"))
                messagebox.showinfo(
                    "Копия удалена",
                    f"Очищено {removed} {word} об аренде копии «{c['copy_id']}, {c['title']}».",
                    parent=self,
                )
            self.refresh()
