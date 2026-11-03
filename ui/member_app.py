"""Интерфейс участника клуба: боковое меню и четыре раздела (только просмотр)."""
from __future__ import annotations

import datetime as dt
import tkinter as tk

import services
from db import DatabaseError
from ui import theme as T
from ui.dialogs import GameDialog
from ui.widgets import (Btn, Col, FilterableTable, ProgressBar, Tile, card, draw_die, enable_mousewheel,
                        fmt_players, label, page_header, stars)

PAD = 24


# ============================================================ каркас
class MemberApp(tk.Frame):
    NAV = [("dashboard", "Мой кабинет", "◆"), ("games", "Мои игры", "♜"),
           ("catalog", "Каталог игр", "☰"), ("tournaments", "Мои турниры", "★")]

    def __init__(self, app, db, session):
        super().__init__(app, bg=T.BG)
        self.app, self.db, self.session = app, db, session
        self.profile = None

        side = tk.Frame(self, bg=T.SIDEBAR, width=236)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = tk.Canvas(side, width=236, height=96, bg=T.SIDEBAR, highlightthickness=0)
        logo.pack()
        draw_die(logo, 44, 48, 38, 5, -0.25, body="#d8c9a8")
        logo.create_text(76, 38, text="ТАВЕРНА", anchor="w", fill=T.GOLD, font=T.F(17, True, head=True))
        logo.create_text(76, 60, text="настольных игр", anchor="w", fill=T.MUTED, font=T.F(10, head=True, italic=True))
        tk.Frame(side, bg=T.BORDER, height=1).pack(fill="x", padx=18, pady=(0, 14))

        self.nav_items = {}
        for key, text, icon in self.NAV:
            self.nav_items[key] = self._nav_item(side, key, text, icon)

        bottom = tk.Frame(side, bg=T.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=18, pady=18)
        tk.Frame(bottom, bg=T.BORDER, height=1).pack(fill="x", pady=(0, 14))
        who = tk.Frame(bottom, bg=T.SIDEBAR)
        who.pack(fill="x")
        ini = "".join(p[0] for p in session.full_name.split()[:2]).upper()
        av = tk.Canvas(who, width=40, height=40, bg=T.SIDEBAR, highlightthickness=0)
        av.pack(side="left")
        av.create_oval(2, 2, 38, 38, fill=T.GOLD_DIM, outline=T.GOLD)
        av.create_text(20, 20, text=ini, fill="#fff6e0", font=T.F(12, True))
        txt = tk.Frame(who, bg=T.SIDEBAR)
        txt.pack(side="left", padx=10)
        label(txt, f"{session.full_name.split()[0]} {session.first_name[0]}.", 10, T.TEXT, bold=True, bg=T.SIDEBAR).pack(anchor="w")
        label(txt, session.login, 9, T.DIM, bg=T.SIDEBAR).pack(anchor="w")
        Btn(bottom, "Выйти", app.logout, kind="ghost", pady=7, size=10).pack(fill="x", pady=(12, 0))

        self.content = tk.Frame(self, bg=T.BG)
        self.content.pack(side="left", fill="both", expand=True)
        self.pages = {"dashboard": DashboardPage(self), "games": MyGamesPage(self),
                      "catalog": CatalogPage(self), "tournaments": TournamentsPage(self)}
        self.current = None
        self.navigate("dashboard")

    def _nav_item(self, parent, key, text, icon):
        row = tk.Frame(parent, bg=T.SIDEBAR, cursor="hand2")
        row.pack(fill="x")
        bar = tk.Frame(row, bg=T.SIDEBAR, width=4)
        bar.pack(side="left", fill="y")
        ic = tk.Label(row, text=icon, bg=T.SIDEBAR, fg=T.MUTED, font=T.F(14), width=2)
        ic.pack(side="left", padx=(14, 4), pady=12)
        tx = tk.Label(row, text=text, bg=T.SIDEBAR, fg=T.MUTED, font=T.F(12, True), anchor="w")
        tx.pack(side="left", fill="x", expand=True)
        parts = (row, ic, tx)

        def paint(bg, fg):
            for w in parts:
                w.config(bg=bg)
            ic.config(fg=fg)
            tx.config(fg=fg)
        for w in parts:
            w.bind("<Button-1>", lambda e, k=key: self.navigate(k))
            w.bind("<Enter>", lambda e, k=key: self.current != k and paint(T.PANEL, T.TEXT))
            w.bind("<Leave>", lambda e, k=key: self.current != k and paint(T.SIDEBAR, T.MUTED))
        return {"bar": bar, "paint": paint}

    def navigate(self, key):
        if self.current:
            self.pages[self.current].pack_forget()
            it = self.nav_items[self.current]
            it["bar"].config(bg=T.SIDEBAR)
            it["paint"](T.SIDEBAR, T.MUTED)
        self.current = key
        it = self.nav_items[key]
        it["bar"].config(bg=T.GOLD)
        it["paint"](T.PANEL, T.GOLD)
        try:
            self.profile = services.get_member_profile(self.db, self.session.user_id)
            self.pages[key].refresh()
        except DatabaseError as e:
            self.app.show_db_error(str(e))
            return
        self.pages[key].pack(fill="both", expand=True, padx=PAD, pady=(24, 20))


# ============================================================ кабинет
class DashboardPage(tk.Frame):
    def __init__(self, owner: MemberApp):
        super().__init__(owner.content, bg=T.BG)
        self.o = owner
        self.hello = tk.Frame(self, bg=T.BG)
        self.hello.pack(fill="x")
        self.title = label(self.hello, "", 26, T.GOLD, head=True)
        self.title.pack(anchor="w")
        self.sub = label(self.hello, "", 11, T.MUTED)
        self.sub.pack(anchor="w", pady=(2, 0))
        from ui.widgets import divider
        divider(self.hello).pack(fill="x", pady=(12, 18))

        self.sub_card = card(self)
        self.sub_card.pack(fill="x")
        top = tk.Frame(self.sub_card, bg=T.PANEL)
        top.pack(fill="x", padx=24, pady=(20, 0))
        left = tk.Frame(top, bg=T.PANEL)
        left.pack(side="left")
        label(left, "ТЕКУЩАЯ ПОДПИСКА", 9, T.MUTED, bold=True).pack(anchor="w")
        self.plan = label(left, "", 32, T.GOLD, head=True, bold=True)
        self.plan.pack(anchor="w")
        self.badge = tk.Label(top, text="", font=T.F(10, True), padx=14, pady=5)
        self.badge.pack(side="right", anchor="n")
        self.bar = ProgressBar(self.sub_card, height=16)
        self.bar.pack(fill="x", padx=24, pady=(14, 6))
        self.left_txt = label(self.sub_card, "", 12, T.TEXT)
        self.left_txt.pack(anchor="w", padx=24)
        self.facts = tk.Frame(self.sub_card, bg=T.PANEL)
        self.facts.pack(fill="x", padx=24, pady=(14, 20))
        self.fact_lbls = {}
        for i, cap in enumerate(("Цена", "Максимум игр на руках", "Длительность")):
            f = tk.Frame(self.facts, bg=T.PANEL_HI, highlightbackground=T.BORDER, highlightthickness=1)
            f.grid(row=0, column=i, padx=(0, 12), sticky="w")
            label(f, cap, 9, T.MUTED).pack(anchor="w", padx=14, pady=(8, 0))
            self.fact_lbls[cap] = label(f, "", 15, T.TEXT, bold=True)
            self.fact_lbls[cap].pack(anchor="w", padx=14, pady=(0, 8))

        tiles = tk.Frame(self, bg=T.BG)
        tiles.pack(fill="x", pady=(16, 0))
        self.tiles = {}
        for i, cap in enumerate(("Игр на руках", "Можно взять ещё", "Турниров сыграно", "Лучшее место")):
            t = Tile(tiles, cap)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            tiles.columnconfigure(i, weight=1, uniform="t")
            self.tiles[cap] = t

        self.contacts = label(self, "", 10, T.DIM)
        self.contacts.pack(anchor="w", pady=(16, 0))

    def refresh(self):
        p, s = self.o.profile, self.o.profile["sub"]
        rentals = services.get_member_rentals(self.o.db, p["member_id"])
        tours = services.get_member_tournaments(self.o.db, p["member_id"])
        self.title.config(text=f"Здравствуйте, {self.o.session.first_name}!")
        self.sub.config(text="Добро пожаловать в клуб. Здесь всё, что касается вашей подписки, игр и турниров.")
        if s["active"]:
            self.plan.config(text=s["plan_name"], fg=T.GOLD)
            self.badge.config(text="● АКТИВНА", bg="#2f3d22", fg=T.GREEN)
            word = services.plural(s["days_left"], ("день", "дня", "дней"))
            self.bar.set(s["progress"], T.GOLD if s["days_left"] > 7 else T.EMBER)
            self.left_txt.config(text=f"До конца подписки: {s['days_left']} {word}  ·  действует до {s['end_date']:%d.%m.%Y}",
                                 fg=T.TEXT if s["days_left"] > 7 else T.EMBER)
            self.fact_lbls["Длительность"].config(text=f"{s['duration_days']} дн.")
        else:
            self.plan.config(text="expired", fg=T.RED)
            self.badge.config(text="● ИСТЕКЛА", bg="#4a2119", fg=T.RED)
            self.bar.set(0)
            self.left_txt.config(text="Подписка закончилась. Для продления обратитесь к администратору клуба.", fg=T.RED)
            self.fact_lbls["Длительность"].config(text="∞ дней")
        self.fact_lbls["Цена"].config(text=f"{s['price']:g} ₽")
        self.fact_lbls["Максимум игр на руках"].config(text=str(s["max_rentals"]))
        free = max(0, s["max_rentals"] - len(rentals))
        self.tiles["Игр на руках"].set(str(len(rentals)))
        self.tiles["Можно взять ещё"].set(str(free), T.GREEN if free else T.MUTED)
        self.tiles["Турниров сыграно"].set(str(len(tours)))
        places = [t["place"] for t in tours if t["place"]]
        self.tiles["Лучшее место"].set(str(min(places)) if places else "—")
        self.contacts.config(text=f"В клубе с {p['reg_date']:%d.%m.%Y}   ·   {p['phone'] or '—'}   ·   {p['email'] or '—'}")


# ============================================================ мои игры
class MyGamesPage(tk.Frame):
    def __init__(self, owner: MemberApp):
        super().__init__(owner.content, bg=T.BG)
        self.o = owner
        page_header(self, "Мои игры", "Игры, которые сейчас у вас на руках. Нажмите на название — откроется карточка.").pack(fill="x")
        self.summary = card(self)
        self.summary.pack(fill="x", pady=(16, 12))
        row = tk.Frame(self.summary, bg=T.PANEL)
        row.pack(fill="x", padx=22, pady=16)
        self.slots = tk.Canvas(row, height=34, bg=T.PANEL, highlightthickness=0, width=300)
        self.slots.pack(side="left")
        self.sum_txt = label(row, "", 12, T.TEXT)
        self.sum_txt.pack(side="left", padx=18)

        wrap = tk.Frame(self, bg=T.BG)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=T.BG, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        from tkinter import ttk
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        sb.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=sb.set)
        self.list = tk.Frame(self.canvas, bg=T.BG)
        self.win = self.canvas.create_window(0, 0, window=self.list, anchor="nw")
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.win, width=e.width))
        enable_mousewheel(self.canvas)

    def refresh(self):
        s = self.o.profile["sub"]
        rentals = services.get_member_rentals(self.o.db, self.o.profile["member_id"])
        taken, limit = len(rentals), s["max_rentals"]
        free = max(0, limit - taken)
        total = max(limit, taken)
        self.slots.delete("all")
        for i in range(total):
            x = 2 + i * 34
            self.slots.create_rectangle(x, 4, x + 28, 30, outline=T.GOLD if i < taken else T.BORDER, width=2,
                                        fill=T.GOLD_DIM if i < taken else T.BG)
            if i < taken:
                self.slots.create_text(x + 14, 17, text="♜", fill="#fff6e0", font=T.F(11))
        self.slots.config(width=max(60, total * 34 + 4))
        if limit == 0 and taken == 0:
            self.sum_txt.config(text="Подписка не активна — взять игры нельзя", fg=T.RED)
        else:
            self.sum_txt.config(text=f"Взято: {taken} из {limit}   ·   можно взять ещё: {free}",
                                fg=T.TEXT if free else T.EMBER)
        for w in self.list.winfo_children():
            w.destroy()
        if not rentals:
            box = card(self.list)
            box.pack(fill="x", pady=6)
            label(box, "На руках пока пусто", 16, T.GOLD, head=True).pack(pady=(26, 4))
            label(box, "Загляните в каталог — на полках ждут свободные игры.", 11, T.MUTED).pack()
            Btn(box, "Открыть каталог", lambda: self.o.navigate("catalog"), padx=18).pack(pady=(14, 26))
            return
        for r in rentals:
            self._card(r)

    def _card(self, r):
        c = card(self.list)
        c.pack(fill="x", pady=5)
        tk.Frame(c, bg=T.GOLD, width=5).pack(side="left", fill="y")
        body = tk.Frame(c, bg=T.PANEL)
        body.pack(side="left", fill="both", expand=True, padx=18, pady=14)
        title = label(body, r["title"], 17, T.GOLD, head=True, bold=True, cursor="hand2")
        title.pack(anchor="w")
        label(body, f"{r['publisher'] or '—'}  ·  {fmt_players(r['min_players'], r['max_players'])} игроков  ·  "
                    f"{r['avg_duration_min'] or '—'} мин  ·  {stars(r['complexity'])}", 10, T.MUTED).pack(anchor="w", pady=(3, 0))
        right = tk.Frame(c, bg=T.PANEL)
        right.pack(side="right", padx=20)
        label(right, "ВЕРНУТЬ НА ПОЛКУ", 8, T.DIM, bold=True).pack(anchor="e")
        label(right, r["place"], 12, T.TEXT, bold=True).pack(anchor="e")
        label(right, f"взята {r['rental_date']:%d.%m.%Y}", 9, T.MUTED).pack(anchor="e")

        due = self.o.profile["sub"]["end_date"]
        open_ = lambda e=None: GameDialog(self.o, r, rental=r, due=due)

        def tint(bg):
            for w in (c, body, right, *body.winfo_children(), *right.winfo_children()):
                if w is not title and str(w.cget("bg")) in (T.PANEL, T.PANEL_HI):
                    w.config(bg=bg)
            title.config(bg=bg, fg=T.GOLD_HI if bg == T.PANEL_HI else T.GOLD)
        for w in (c, body, right, *body.winfo_children(), *right.winfo_children()):
            w.bind("<Button-1>", open_)
            w.bind("<Enter>", lambda e: tint(T.PANEL_HI))
            w.bind("<Leave>", lambda e: tint(T.PANEL))
            w.config(cursor="hand2")


# ============================================================ каталог
class CatalogPage(tk.Frame):
    def __init__(self, owner: MemberApp):
        super().__init__(owner.content, bg=T.BG)
        self.o = owner
        page_header(self, "Каталог игр", "Игры со свободными копиями на полках. Фильтры работают как в таблице Excel.").pack(fill="x")
        cols = [
            Col("title", "Название", 170, stretch=True),
            Col("publisher", "Издатель", 120, stretch=True),
            Col("min_players", "Игроков от", 112, "center", sort=lambda r: r["min_players"],
                tokens=lambda r: {str(r["min_players"])}),
            Col("max_players", "до", 56, "center", sort=lambda r: r["max_players"],
                tokens=lambda r: {str(r["max_players"])}),
            Col("avg_duration_min", "Время, мин", 118, "center", sort=lambda r: r["avg_duration_min"] or 0,
                display=lambda r: str(r["avg_duration_min"] or "—"), tokens=lambda r: {str(r["avg_duration_min"] or "—")}),
            Col("complexity", "Сложность", 112, "center", display=lambda r: stars(r["complexity"]),
                tokens=lambda r: {str(r["complexity"])}, label=lambda t: f"{t} из 5  {stars(int(t))}"),
            Col("copies", "Копий", 80, "center", sort=lambda r: r["copies"], tokens=lambda r: {str(r["copies"])}),
            Col("conditions_text", "Состояние копий", 166, stretch=True,
                tokens=lambda r: set(r["conditions"]),
                label=lambda t: f"{services.COND_PLURAL[t]}  ({t})",
                sort=lambda r: r["conditions_text"]),
        ]
        self.table = FilterableTable(self, cols, on_open=lambda g: GameDialog(self.o, g),
                                     hint="Двойной клик по строке — карточка игры")
        self.table.pack(fill="both", expand=True, pady=(14, 0))

    def refresh(self):
        self.table.set_rows(services.get_catalog(self.o.db))


# ============================================================ турниры
class TournamentsPage(tk.Frame):
    def __init__(self, owner: MemberApp):
        super().__init__(owner.content, bg=T.BG)
        self.o = owner
        page_header(self, "Мои турниры", "Прошедшие турниры, в которых вы участвовали.").pack(fill="x")
        cols = [
            Col("game_title", "Игра", 210, stretch=True),
            Col("event_date", "Дата", 110, "center", display=lambda r: f"{r['event_date']:%d.%m.%Y}",
                tokens=lambda r: {r["event_date"].isoformat()},
                label=lambda t: f"{t[8:10]}.{t[5:7]}.{t[:4]}"),
            Col("location", "Расположение", 210, stretch=True, display=lambda r: r["location"] or "—"),
            Col("max_participants", "Макс. участников", 164, "center", sort=lambda r: r["max_participants"],
                tokens=lambda r: {str(r["max_participants"])}),
            Col("real_participants", "Участвовало", 124, "center", sort=lambda r: r["real_participants"],
                tokens=lambda r: {str(r["real_participants"])}),
            Col("place", "Моё место", 112, "center", sort=lambda r: r["place"] or 9999,
                display=lambda r: f"{r['place']}" if r["place"] else "—",
                tokens=lambda r: {str(r["place"]) if r["place"] else "—"}),
        ]
        styles = {"p1": {"foreground": T.GOLD_HI}, "p2": {"foreground": "#d5d0c4"}, "p3": {"foreground": "#d99a62"}}
        self.table = FilterableTable(self, cols, row_tag=lambda r: f"p{r['place']}" if r["place"] in (1, 2, 3) else None,
                                     tag_styles=styles, hint="Золото, серебро и бронза — призовые места")
        self.table.pack(fill="both", expand=True, pady=(14, 0))

    def refresh(self):
        self.table.set_rows(services.get_member_tournaments(self.o.db, self.o.profile["member_id"]))
