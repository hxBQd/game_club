"""Экран входа: деревянный стол, кости, карточка авторизации."""
from __future__ import annotations

import random
import tkinter as tk

import config
import services
from db import DatabaseError
from ui import theme as T
from ui.widgets import Btn, draw_die, label


class LoginFrame(tk.Frame):
    def __init__(self, app, db, startup_error: str | None = None):
        super().__init__(app, bg=T.BG)
        self.app, self.db = app, db
        self.failures, self.locked_until = 0, 0
        self.bg = tk.Canvas(self, bg=T.BG, highlightthickness=0)
        self.bg.place(relwidth=1, relheight=1)
        self.bg.bind("<Configure>", lambda e: self._paint_table())

        panel = tk.Frame(self, bg=T.PANEL, highlightbackground=T.GOLD_DIM, highlightthickness=2)
        panel.place(relx=0.5, rely=0.5, anchor="center")
        inner = tk.Frame(panel, bg=T.PANEL, padx=46, pady=30)
        inner.pack()

        logo = tk.Canvas(inner, width=190, height=100, bg=T.PANEL, highlightthickness=0)
        logo.pack()
        draw_die(logo, 70, 52, 56, 5, -0.28)
        draw_die(logo, 122, 50, 52, 3, 0.35)
        label(inner, "ТАВЕРНА", 30, T.GOLD, bold=True, head=True).pack(pady=(4, 0))
        label(inner, "настольных игр", 14, T.MUTED, head=True, italic=True).pack()
        label(inner, "Личный кабинет участника клуба", 10, T.DIM).pack(pady=(6, 18))

        self.login_var, self.pass_var = tk.StringVar(), tk.StringVar()
        self.login_entry = self._field(inner, "Логин", self.login_var)
        self.pass_entry = self._field(inner, "Пароль", self.pass_var, secret=True)
        self.msg = label(inner, startup_error or "", 10, T.RED, wraplength=300, justify="left")
        self.msg.pack(anchor="w", pady=(10, 0))
        self.btn = Btn(inner, "Войти в таверну", self._submit, size=12, pady=11)
        self.btn.pack(fill="x", pady=(14, 0))
        label(inner, "Нет аккаунта? Обратитесь к администратору клуба.", 9, T.DIM).pack(pady=(14, 0))

        for e in (self.login_entry, self.pass_entry):
            e.bind("<Return>", lambda ev: self._submit())
        self.login_entry.focus_set()

    # ---- оформление
    def _field(self, parent, caption, var, secret=False):
        label(parent, caption, 10, T.MUTED).pack(anchor="w", pady=(8, 3))
        e = tk.Entry(parent, textvariable=var, width=30, bg=T.PANEL_HI, fg=T.TEXT, insertbackground=T.GOLD,
                     relief="flat", font=T.F(12), highlightthickness=1, highlightbackground=T.BORDER,
                     highlightcolor=T.GOLD, show="•" if secret else "")
        e.pack(fill="x", ipady=7)
        return e

    def _paint_table(self):
        c = self.bg
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        rnd = random.Random(11)
        plank = 74
        y = 0
        while y < h:
            shade = rnd.choice(["#1a1310", "#1d1511", "#17100d", "#1f1612"])
            c.create_rectangle(0, y, w, y + plank, fill=shade, outline="")
            for _ in range(10):                      # волокна
                gy = y + rnd.randint(6, plank - 6)
                x0 = rnd.randint(0, w)
                c.create_line(x0, gy, x0 + rnd.randint(60, 320), gy, fill="#241a14")
            c.create_line(0, y + plank, w, y + plank, fill="#0e0a07", width=2)
            x = rnd.randint(0, 300)
            while x < w:                             # стыки досок
                c.create_line(x, y, x, y + plank, fill="#0e0a07", width=2)
                x += rnd.randint(380, 700)
            y += plank
        for cx, cy, v, a, s in ((90, h - 90, 4, 0.4, 46), (w - 100, 100, 6, -0.5, 50), (w - 190, h - 70, 2, 0.2, 40)):
            draw_die(c, cx, cy, s, v, a, body="#8b7a5f", pip="#2a1f14")

    # ---- вход
    def _submit(self):
        import time
        now = time.time()
        if now < self.locked_until:
            return
        try:
            self.db.connect()
            session = services.authenticate(self.db, self.login_var.get(), self.pass_var.get())
            services.recompute_subscriptions(self.db)
        except services.AuthError as e:
            self.failures += 1
            self.pass_var.set("")
            if self.failures >= config.MAX_LOGIN_ATTEMPTS:
                self.failures = 0
                self.locked_until = now + config.LOCKOUT_SECONDS
                self._countdown()
            else:
                self._error(str(e))
            return
        except DatabaseError as e:
            self._error(str(e))
            return
        self.app.open_session(session)

    def _error(self, text):
        self.msg.config(text=text, fg=T.RED)

    def _countdown(self):
        import time
        left = int(self.locked_until - time.time()) + 1
        if left > 0:
            self.btn.set_enabled(False)
            self._error(f"Слишком много попыток. Подождите {left} с.")
            self.after(1000, self._countdown)
        else:
            self.btn.set_enabled(True)
            self.msg.config(text="")
