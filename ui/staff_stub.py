"""Заглушка для персонала: вход работает, рабочие вкладки будут добавлены позже."""
import tkinter as tk

from ui import theme as T
from ui.widgets import Btn, card, divider, draw_die, label

ROLES = {"director": "Директор", "manager": "Менеджер", "manager_games": "Менеджер по играм",
         "manager_tournaments": "Менеджер по турнирам", "intern": "Стажёр"}


class StaffStub(tk.Frame):
    def __init__(self, app, session):
        super().__init__(app, bg=T.BG)
        box = card(self)
        box.place(relx=0.5, rely=0.5, anchor="center")
        inner = tk.Frame(box, bg=T.PANEL, padx=50, pady=34)
        inner.pack()
        c = tk.Canvas(inner, width=120, height=80, bg=T.PANEL, highlightthickness=0)
        c.pack()
        draw_die(c, 60, 40, 50, 6, 0.3)
        label(inner, f"Добро пожаловать, {session.first_name}", 20, T.GOLD, head=True, bold=True).pack(pady=(6, 2))
        label(inner, f"{session.position} · {ROLES.get(session.staff_role, session.staff_role)}", 11, T.MUTED).pack()
        divider(inner, bg=T.PANEL).pack(fill="x", pady=16)
        label(inner, "Рабочее место персонала в разработке.\nВсе таблицы, выдача игр и турниры появятся здесь.",
              11, T.TEXT, justify="center").pack()
        Btn(inner, "Выйти", app.logout, kind="ghost").pack(pady=(22, 0))
