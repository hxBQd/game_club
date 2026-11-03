"""Слой доступа к данным: единственное место, где есть соединение с СУБД.

Все запросы используют параметры «?» (SQL Server через pyodbc).
"""
from __future__ import annotations

import datetime as dt
import re

import config

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DatabaseError(Exception):
    """Понятная пользователю ошибка работы с базой."""


def _from_db(v):
    if isinstance(v, str) and _ISO_DATE.match(v):
        return dt.date.fromisoformat(v)
    if isinstance(v, dt.datetime):
        return v.date()
    return v


class Database:
    def __init__(self):
        self._conn = None

    # ---- соединение ----------------------------------------------------------------
    def connect(self):
        if self._conn is not None:
            return
        try:
            import pyodbc
        except ImportError as e:
            raise DatabaseError("Не установлен модуль pyodbc.\nВыполните: pip install pyodbc") from e
        drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
        if not drivers:
            raise DatabaseError("Не найден ODBC-драйвер для SQL Server.\n"
                                "Установите «ODBC Driver 17/18 for SQL Server».")
        # предпочитаем самый новый «ODBC Driver NN for SQL Server»
        drivers.sort(key=lambda d: (("ODBC Driver" in d), d))
        parts = [f"DRIVER={{{drivers[-1]}}}", f"SERVER={config.DB_SERVER}",
                 f"DATABASE={config.DB_NAME}", "TrustServerCertificate=yes"]
        if config.DB_USER:
            parts += [f"UID={config.DB_USER}", f"PWD={config.DB_PASSWORD}"]
        else:
            parts.append("Trusted_Connection=yes")
        try:
            self._conn = pyodbc.connect(";".join(parts), timeout=8)
        except pyodbc.Error as e:
            raise DatabaseError(f"Не удалось подключиться к серверу «{config.DB_SERVER}», "
                                f"база «{config.DB_NAME}».\n\n{e}") from e

    def close(self):
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    # ---- запросы -------------------------------------------------------------------
    def query(self, sql: str, params=()) -> list[dict]:
        self.connect()
        try:
            cur = self._conn.cursor()
            cur.execute(sql, tuple(params))
            names = [d[0] for d in cur.description]
            rows = [{n: _from_db(v) for n, v in zip(names, r)} for r in cur.fetchall()]
            cur.close()
            return rows
        except Exception as e:
            raise DatabaseError(f"Ошибка запроса к базе данных:\n{e}") from e

    def run(self, ops) -> None:
        """Выполняет несколько РАЗНЫХ изменений одной транзакцией: ops = [(sql, params), ...].
        Если упал хотя бы один запрос — откатываются все."""
        self.connect()
        try:
            cur = self._conn.cursor()
            for sql, params in ops:
                cur.execute(sql, tuple(params))
            self._conn.commit()
            cur.close()
        except Exception as e:
            try:
                self._conn.rollback()
            except Exception:
                pass
            raise DatabaseError(f"Ошибка изменения данных:\n{e}") from e

    def execute_many(self, sql: str, seq) -> int:
        """Выполняет изменение для набора параметров в одной транзакции."""
        self.connect()
        try:
            cur = self._conn.cursor()
            n = 0
            for params in seq:
                cur.execute(sql, tuple(params))
                n += 1
            self._conn.commit()
            cur.close()
            return n
        except Exception as e:
            try:
                self._conn.rollback()
            except Exception:
                pass
            raise DatabaseError(f"Ошибка изменения данных:\n{e}") from e
