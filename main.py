"""Точка входа: python main.py [--demo]"""
import sys

if "--demo" in sys.argv:
    import config
    config.DEMO = True

import tkinter as tk
from tkinter import messagebox

import config
import permissions
import services
from db import Database, DatabaseError
from ui import theme as T


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        try:                                    # чёткий текст на Windows с масштабированием
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        T.init(self)
        self._set_title()
        self.configure(bg=T.BG)
        w, h = 1240, 780
        x, y = (self.winfo_screenwidth() - w) // 2, max(0, (self.winfo_screenheight() - h) // 2 - 20)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(1080, 700)
        self.db, self.view = Database(), None
        error = None
        try:                                    # пересчёт сроков подписок при запуске
            self.db.connect()
            services.recompute_subscriptions(self.db)
        except DatabaseError as e:
            error = str(e)
        self.show_login(error)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _swap(self, frame):
        if self.view is not None:
            self.view.destroy()
        self.view = frame
        frame.pack(fill="both", expand=True)

    def _set_title(self, suffix=""):
        self.title(config.APP_TITLE + (" — ДЕМО" if config.DEMO else "") + (f" — {suffix}" if suffix else ""))

    def show_login(self, error=None):
        from ui.login import LoginFrame
        self._set_title()
        self._swap(LoginFrame(self, self.db, error))

    def open_session(self, session):
        if session.role == "member":            # участник видит только «Кабинет участника»
            from ui.member_app import MemberApp
            self._set_title("Кабинет участника")
            self._swap(MemberApp(self, self.db, session))
        elif permissions.is_known_role(session.staff_role):     # любая роль из матрицы прав
            from ui.staff_app import StaffApp
            self._set_title(f"рабочее место · {permissions.ROLE_TITLES[session.staff_role]}")
            self._swap(StaffApp(self, self.db, session))
        else:                                   # роль есть в БД, но не описана в permissions — заглушка
            from ui.staff_stub import StaffStub
            self._set_title()
            self._swap(StaffStub(self, session))

    def logout(self):
        self.show_login()

    def show_db_error(self, text):
        messagebox.showerror("Ошибка базы данных", text, parent=self)
        self.show_login(text)

    def on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
