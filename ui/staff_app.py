"""Рабочее место персонала: боковое меню и страницы для любой роли сотрудника.
Какие пункты меню видны — решает permissions.can (матрица прав). Кнопки ВНУТРИ страниц пока
управляются прежним staff_services.ROLE_CAPS (полные права только у директора) — см. README."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import permissions
from db import DatabaseError
from ui import theme as T
from ui.staff_pages import (CopiesPage, DashboardPage, GamesPage, MembersPage, PlansPage, RentalsPage,
                            StaffListPage, TournamentsPage)
from ui.widgets import Btn, draw_die, label

PAD = 24


class StaffApp(tk.Frame):
    # (ключ, подпись, значок, действие из permissions.ACTIONS, нужное для показа пункта)
    NAV = [("РАБОТА", [("dashboard", "Обзор", "◆", "view_dashboard"),
                       ("rentals", "Выдача игр", "⇄", "view_rentals")]),
           ("КЛУБ", [("members", "Участники", "☺", "view_members"), ("games", "Игры", "♜", "view_games"),
                     ("categories", "Категории игр", "☰", "view_categories"),
                     ("copies", "Копии на полках", "▤", "view_copies"),
                     ("tournaments", "Турниры", "★", "view_tournaments")]),
           ("УПРАВЛЕНИЕ", [("plans", "Тарифы", "₽", "view_plans"), ("staff", "Персонал", "♚", "view_staff")])]

    PAGES = {"dashboard": DashboardPage, "rentals": RentalsPage, "members": MembersPage, "games": GamesPage,
             "copies": CopiesPage, "tournaments": TournamentsPage, "plans": PlansPage, "staff": StaffListPage}

    # Пункты меню без готовой формы: по клику — понятное сообщение (форма появится в следующих шагах).
    STUBS = {"categories": ("Категории игр", "categories_edit",
                            "Раздел «Категории игр» ещё не реализован.",
                            "Здесь можно будет добавлять, изменять и удалять категории игр.",
                            "Здесь будет просмотр категорий игр.")}

    NOTICE = ("Права роли «{role}» подключаются к формам поэтапно: пока кнопки действий "
              "(выдача, правка, удаление) в разделах не показываются, доступен просмотр.")

    def __init__(self, app, db, session):
        super().__init__(app, bg=T.BG)
        self.app, self.db, self.session = app, db, session

        side = tk.Frame(self, bg=T.SIDEBAR, width=236)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        # нижний блок упаковываем первым — чтобы «Выйти» не пропадало на низких окнах
        bottom = tk.Frame(side, bg=T.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=18, pady=16)
        tk.Frame(bottom, bg=T.BORDER, height=1).pack(fill="x", pady=(0, 12))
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
        label(txt, session.position or "Персонал", 9, T.DIM, bg=T.SIDEBAR).pack(anchor="w")
        Btn(bottom, "Выйти", app.logout, kind="ghost", pady=7, size=10).pack(fill="x", pady=(12, 0))

        logo = tk.Canvas(side, width=236, height=92, bg=T.SIDEBAR, highlightthickness=0)
        logo.pack()
        draw_die(logo, 44, 46, 38, 5, -0.25, body="#d8c9a8")
        logo.create_text(76, 36, text="ТАВЕРНА", anchor="w", fill=T.GOLD, font=T.F(17, True, head=True))
        logo.create_text(76, 58, text="рабочее место", anchor="w", fill=T.MUTED, font=T.F(10, head=True, italic=True))
        tk.Frame(side, bg=T.BORDER, height=1).pack(fill="x", padx=18, pady=(0, 6))

        self.nav_items = {}
        for caption, items in self.NAV:
            shown = [it for it in items if permissions.can(session, it[3])]     # меню по матрице прав
            if not shown:
                continue
            label(side, caption, 8, T.DIM, bold=True, bg=T.SIDEBAR).pack(anchor="w", padx=22, pady=(10, 2))
            for key, text, icon, _action in shown:
                self.nav_items[key] = self._nav_item(side, key, text, icon)

        self.content = tk.Frame(self, bg=T.BG)
        self.content.pack(side="left", fill="both", expand=True)
        if session.staff_role != "director":
            bar = tk.Frame(self.content, bg=T.PANEL)
            bar.pack(fill="x", padx=PAD, pady=(14, 0))
            label(bar, self.NOTICE.format(role=permissions.ROLE_TITLES.get(session.staff_role, session.staff_role)),
                  10, T.MUTED, bg=T.PANEL, justify="left", wraplength=860, anchor="w").pack(fill="x", padx=14, pady=8)
        self.pages = {key: cls(self) for key, cls in self.PAGES.items() if key in self.nav_items}
        self.current = None
        self.navigate(next(k for k in self.nav_items if k in self.pages))

    def _nav_item(self, parent, key, text, icon):
        row = tk.Frame(parent, bg=T.SIDEBAR, cursor="hand2")
        row.pack(fill="x")
        bar = tk.Frame(row, bg=T.SIDEBAR, width=4)
        bar.pack(side="left", fill="y")
        ic = tk.Label(row, text=icon, bg=T.SIDEBAR, fg=T.MUTED, font=T.F(13), width=2)
        ic.pack(side="left", padx=(14, 4), pady=8)
        tx = tk.Label(row, text=text, bg=T.SIDEBAR, fg=T.MUTED, font=T.F(11, True), anchor="w")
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
        if key in self.STUBS:
            title, edit_action, head, with_edit, view_only = self.STUBS[key]
            messagebox.showinfo(title, head + "\n\n" + (with_edit if permissions.can(self.session, edit_action)
                                                       else view_only), parent=self)
            return
        if key not in self.pages:
            return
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
            self.pages[key].refresh()
        except DatabaseError as e:
            self.app.show_db_error(str(e))
            return
        self.pages[key].pack(fill="both", expand=True, padx=PAD, pady=(24, 20))

    def quick(self, key, method):
        """Перейти на страницу и сразу вызвать её действие (например, «Выдать игру» с обзора)."""
        self.navigate(key)
        getattr(self.pages[key], method)()
