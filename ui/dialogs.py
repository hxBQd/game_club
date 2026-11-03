"""Карточка игры (окно доп. информации)."""
from __future__ import annotations

import tkinter as tk

import services
from ui import theme as T
from ui.widgets import Btn, ShelfDiagram, card, divider, fmt_players, label, stars


def _fact(parent, caption, value, col):
    f = tk.Frame(parent, bg=T.PANEL_HI, highlightbackground=T.BORDER, highlightthickness=1)
    f.grid(row=0, column=col, padx=(0, 10), sticky="nsew")
    label(f, caption, 9, T.MUTED).pack(anchor="w", padx=12, pady=(8, 0))
    label(f, value, 14, T.TEXT, bold=True).pack(anchor="w", padx=12, pady=(0, 8))


class GameDialog(tk.Toplevel):
    """rental != None — игра на руках (показываем, куда вернуть); иначе — игра из каталога."""
    def __init__(self, parent, game: dict, rental: dict | None = None, due=None):
        super().__init__(parent)
        self.title(game["title"])
        self.configure(bg=T.PANEL)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=26)
        body.pack()

        label(body, game["title"], 24, T.GOLD, head=True, bold=True, wraplength=560, justify="left").pack(anchor="w")
        label(body, f"Издатель: {game.get('publisher') or '—'}", 11, T.MUTED).pack(anchor="w", pady=(2, 12))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(0, 14))

        facts = tk.Frame(body, bg=T.PANEL)
        facts.pack(anchor="w")
        items = [("Игроков", fmt_players(game["min_players"], game["max_players"])),
                 ("Среднее время", f"{game['avg_duration_min']} мин" if game.get("avg_duration_min") else "—"),
                 ("Сложность", f"{stars(game['complexity'])}  {game['complexity']}/5")]
        for i, (cap, val) in enumerate(items):
            _fact(facts, cap, val, i)

        if rental:
            label(body, "Куда вернуть игру", 12, T.GOLD, bold=True, head=True).pack(anchor="w", pady=(20, 4))
            row = tk.Frame(body, bg=T.PANEL)
            row.pack(anchor="w")
            loc = card(row, bg=T.PANEL_HI)
            loc.pack(side="left", anchor="n", padx=(0, 18))
            for cap, val in (("Шкаф", rental["bookcase"]), ("Полка", rental["shelf_number"]),
                             ("Ряд", rental["row_no"])):
                c = tk.Frame(loc, bg=T.PANEL_HI)
                c.pack(side="left", padx=14, pady=10)
                label(c, val, 28, T.GOLD_HI, bold=True, head=True).pack()
                label(c, cap, 9, T.MUTED).pack()
            info = tk.Frame(row, bg=T.PANEL)
            info.pack(side="left", anchor="n")
            label(info, f"Взята: {rental['rental_date']:%d.%m.%Y}", 11, T.TEXT).pack(anchor="w")
            label(info, f"Состояние: {services.COND_SINGLE.get(rental['condition_status'], '—')}", 11, T.MUTED).pack(anchor="w", pady=2)
            late = rental.get("days_left")
            if not due:
                due_txt, due_col = "Срок возврата не указан — верните игру", T.RED
            elif late is not None and late < 0:
                due_txt = f"Вернуть до: {due:%d.%m.%Y} — просрочено на {-late} дн."
                due_col = T.RED
            else:
                due_txt, due_col = f"Вернуть до: {due:%d.%m.%Y}", T.TEXT
            label(info, due_txt, 11, due_col, bold=due_col == T.RED).pack(anchor="w")
            ShelfDiagram(body, rental["bookcase"], rental["shelf_number"], rental["row_no"]).pack(anchor="w", pady=(14, 0))
        else:
            label(body, "Экземпляры на полке", 12, T.GOLD, bold=True, head=True).pack(anchor="w", pady=(20, 6))
            box = card(body, bg=T.PANEL_HI)
            box.pack(anchor="w", fill="x")
            for code in services.COND_ORDER:
                n = game["conditions"].get(code, 0)
                if n:
                    r = tk.Frame(box, bg=T.PANEL_HI)
                    r.pack(fill="x", padx=14, pady=4)
                    label(r, services.COND_PLURAL[code].capitalize(), 11, T.TEXT).pack(side="left")
                    label(r, f"{n} шт.", 11, T.GOLD, bold=True).pack(side="right", padx=(40, 0))
            label(body, f"Всего свободно: {game['copies']}", 10, T.MUTED).pack(anchor="w", pady=(6, 0))

        Btn(body, "Закрыть", self.destroy, kind="ghost").pack(anchor="e", pady=(20, 0))
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - self.winfo_width()) // 2
        y = top.winfo_rooty() + max(20, (top.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.wait_visibility()
        self.grab_set()
        self.focus_set()
