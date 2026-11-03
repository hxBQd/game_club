"""Окно подтверждения для стажёра: логин и пароль директора/менеджера (не самого стажёра).

Проверку делает staff_services.confirm_by_staff; здесь только окно и защита от подбора пароля
(те же MAX_LOGIN_ATTEMPTS / LOCKOUT_SECONDS из config, что и на экране входа; счётчик общий на всё
приложение, поэтому закрыть и открыть окно заново — не обход).
"""
from __future__ import annotations

import time
import tkinter as tk

import config
import staff_services as S
from db import DatabaseError
from ui import theme as T
from ui.forms import ModalDialog
from ui.widgets import Btn, divider, label

_lock = {"fails": 0, "until": 0.0}


class StaffConfirmDialog(ModalDialog):
    """После закрытия результат — в self.result: staff_id подтвердившего или None (отмена)."""
    def __init__(self, parent, db, session, action_text: str):
        super().__init__(parent, "Подтверждение сотрудника")
        self.db, self.session, self.result = db, session, None
        body = tk.Frame(self, bg=T.PANEL, padx=30, pady=24)
        body.pack()
        label(body, "Нужно подтверждение", 20, T.GOLD, head=True, bold=True).pack(anchor="w")
        label(body, action_text, 11, T.TEXT, wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))
        label(body, "Попросите директора или менеджера ввести свой логин и пароль.\n"
                    "Операция будет записана на вас.", 10, T.MUTED, wraplength=420, justify="left"
              ).pack(anchor="w", pady=(6, 0))
        divider(body, bg=T.PANEL).pack(fill="x", pady=(10, 2))
        self.login_var, self.pass_var = tk.StringVar(), tk.StringVar()
        login = self._field(body, "Логин сотрудника", self.login_var)
        self._field(body, "Пароль", self.pass_var, secret=True)
        self.error = label(body, "", 10, T.RED, wraplength=420, justify="left")
        self.error.pack(anchor="w", pady=(10, 0))
        btns = tk.Frame(body, bg=T.PANEL)
        btns.pack(fill="x", pady=(14, 0))
        self.ok_btn = Btn(btns, "Подтвердить", self._submit)
        self.ok_btn.pack(side="left")
        Btn(btns, "Отмена", self.destroy, kind="ghost").pack(side="left", padx=10)
        self.bind("<Return>", lambda e: self._submit())
        self.show()
        login.focus_set()

    def _field(self, parent, caption, var, secret=False):
        label(parent, caption, 10, T.MUTED).pack(anchor="w", pady=(10, 3))
        e = tk.Entry(parent, textvariable=var, width=38, bg=T.PANEL_HI, fg=T.TEXT, insertbackground=T.GOLD,
                     relief="flat", font=T.F(11), highlightthickness=1, highlightbackground=T.BORDER,
                     highlightcolor=T.GOLD, show="•" if secret else "")
        e.pack(fill="x", ipady=6)
        return e

    def _submit(self):
        wait = int(_lock["until"] - time.time()) + 1
        if wait > 0:
            self.error.config(text=f"Слишком много попыток. Подождите {wait} с.")
            return
        try:
            staff_id = S.confirm_by_staff(self.db, self.session, self.login_var.get(), self.pass_var.get())
        except S.StaffError as e:
            _lock["fails"] += 1
            if _lock["fails"] >= config.MAX_LOGIN_ATTEMPTS:
                _lock["fails"], _lock["until"] = 0, time.time() + config.LOCKOUT_SECONDS
                self.error.config(text=f"Слишком много попыток. Подождите {config.LOCKOUT_SECONDS} с.")
            else:
                self.error.config(text=str(e))
            self.pass_var.set("")
            return
        except DatabaseError as e:
            self.error.config(text=str(e))
            return
        _lock["fails"] = 0
        self.result = staff_id
        self.destroy()


def ask_staff_confirmation(parent, db, session, action_text: str) -> int | None:
    """Показывает окно и ждёт. Возвращает staff_id подтвердившего или None, если отменили."""
    dlg = StaffConfirmDialog(parent, db, session, action_text)
    parent.wait_window(dlg)
    return dlg.result
