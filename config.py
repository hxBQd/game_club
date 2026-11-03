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
NULLIFY_EXPIRED_PLANS = False

# Штраф за просрочку, ₽ в день.
FINE_PER_DAY = float(os.environ.get("BGC_FINE_PER_DAY", "0"))

# Защита от подбора пароля в окне входа
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 30
