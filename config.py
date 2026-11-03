"""Настройки приложения «Таверна настольных игр».

Любой параметр можно переопределить переменной окружения (BGC_...), чтобы не править файл.
"""
import os

APP_TITLE = "Таверна настольных игр"

# --- Подключение к SQL Server ---------------------------------------------------------
# Должно совпадать с тем, что вы использовали в прошлой программе (app.py).
DB_SERVER = os.environ.get("BGC_SERVER", r"localhost\SQLEXPRESS")
DB_NAME = os.environ.get("BGC_DATABASE", "BoardGameClub")
# Если DB_USER пуст — используется вход через Windows (Trusted_Connection).
DB_USER = os.environ.get("BGC_USER", "")
DB_PASSWORD = os.environ.get("BGC_PASSWORD", "")

# --- Поведение ------------------------------------------------------------------------
# True: при запуске у участников с истёкшей подпиской plan_id становится NULL
# (так вы описали в задании). False: подписка только отображается как expired, данные не меняются.
NULLIFY_EXPIRED_PLANS = True

# Демо-режим: вместо SQL Server используется локальный файл demo.db (SQLite) с тестовыми данными.
# Нужен только чтобы посмотреть интерфейс без базы. Включается ключом --demo.
DEMO = os.environ.get("BGC_DEMO", "") == "1"
DEMO_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo.db")

# Штраф за просрочку, ₽ в день. При приёме возврата подставляется в поле «Штраф» (можно изменить вручную).
# 0 — штраф автоматически не предлагается.
FINE_PER_DAY = float(os.environ.get("BGC_FINE_PER_DAY", "0"))

# Защита от подбора пароля в окне входа
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 30
