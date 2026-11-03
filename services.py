"""Бизнес-логика: вход, подписки, игры участника, каталог, турниры.

Формы (ui/) обращаются только сюда; SQL живёт здесь и в db.py.
"""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from dataclasses import dataclass

import config
import security
from db import Database

COND_ORDER = ["new", "good", "worn", "damaged"]
COND_PLURAL = {"new": "новые", "good": "хорошие", "worn": "ношенные", "damaged": "повреждённые"}
COND_SINGLE = {"new": "новая", "good": "хорошая", "worn": "ношенная", "damaged": "повреждённая"}


def plural(n: int, forms: tuple[str, str, str]) -> str:
    n = abs(int(n))
    if 11 <= n % 100 <= 14:
        return forms[2]
    r = n % 10
    return forms[0] if r == 1 else forms[1] if 2 <= r <= 4 else forms[2]


class AuthError(Exception):
    pass


@dataclass
class Session:
    """Кто вошёл в систему. Создаётся только в authenticate().

    role        тип пользователя: 'member' (участник клуба) | 'staff' (сотрудник)
    staff_role  роль сотрудника из ACCOUNTS.role: director | manager | manager_games |
                manager_tournaments | intern ('' у участника)
    member_id   MEMBERS.member_id (у сотрудника 0)
    staff_id    STAFF.staff_id — пишется в RENTALS.staff_id (у участника 0)
    account_id  ACCOUNTS.account_id (у участника 0)
    user_id     для обратной совместимости: member_id у участника, account_id у сотрудника
    full_name   ФИО из MEMBERS / STAFF;  position — должность (только сотрудник)
    """
    role: str
    user_id: int
    login: str
    full_name: str
    position: str = ""
    staff_role: str = ""
    staff_id: int = 0
    member_id: int = 0
    account_id: int = 0

    @property
    def is_member(self) -> bool:
        return self.role == "member"

    @property
    def is_staff(self) -> bool:
        return self.role == "staff"

    @property
    def first_name(self) -> str:
        parts = self.full_name.split()
        return parts[1] if len(parts) > 1 else parts[0]


# ---------------------------------------------------------------- подписки
def subscription_info(row: dict, today: dt.date) -> dict:
    """Состояние подписки по строке MEMBERS+MEMBERSHIP_PLANS.
    days_left = duration_days - (сегодня - reg_date); нет плана или <= 0 -> expired."""
    if row.get("plan_id") is not None and row.get("duration_days"):
        duration = int(row["duration_days"])
        left = duration - (today - row["reg_date"]).days
        if left > 0:
            return {"active": True, "plan_name": row["plan_name"], "price": row["price"],
                    "max_rentals": int(row["max_active_rentals"]), "duration_days": duration,
                    "days_left": left, "end_date": row["reg_date"] + dt.timedelta(days=duration),
                    "progress": left / duration}
    return {"active": False, "plan_name": "expired", "price": 0, "max_rentals": 0,
            "duration_days": None, "days_left": 0, "end_date": None, "progress": 0.0}


def recompute_subscriptions(db: Database, today: dt.date | None = None) -> int:
    """Пересчёт сроков всех подписок относительно сегодняшнего дня.
    Истёкшим ставится plan_id = NULL. Возвращает число истёкших."""
    today = today or dt.date.today()
    rows = db.query("SELECT m.member_id, m.reg_date, p.duration_days FROM MEMBERS m "
                    "JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id")
    expired = [r["member_id"] for r in rows
               if r["duration_days"] - (today - r["reg_date"]).days <= 0]
    if expired and config.NULLIFY_EXPIRED_PLANS:
        db.execute_many("UPDATE MEMBERS SET plan_id = NULL WHERE member_id = ?",
                        [(i,) for i in expired])
    return len(expired)


# ---------------------------------------------------------------- вход
# Участники и персонал входят одинаково, различаются только таблицы. Тексты запросов
# фиксированы здесь (не собираются из ввода), логин передаётся параметром «?».
_ACCOUNT_SQL = {
    "member": "SELECT ma.member_id, ma.login, ma.password_hash, m.full_name "
              "FROM MEMBER_ACCOUNTS ma JOIN MEMBERS m ON m.member_id = ma.member_id "
              "WHERE ma.login = ?",
    "staff": "SELECT a.account_id, a.staff_id, a.login, a.password_hash, a.role, "
             "s.full_name, s.position "
             "FROM ACCOUNTS a JOIN STAFF s ON s.staff_id = a.staff_id "
             "WHERE a.login = ?",
}


def check_credentials(db: Database, kind: str, login: str, password: str) -> dict | None:
    """Единая проверка пароля. kind: 'member' (MEMBER_ACCOUNTS+MEMBERS) или 'staff' (ACCOUNTS+STAFF).
    Возвращает строку учётной записи (с ФИО) или None, если логина нет или пароль неверен."""
    rows = db.query(_ACCOUNT_SQL[kind], (login,))
    if rows and security.verify_password(password, rows[0]["password_hash"]):
        return rows[0]
    return None


def authenticate(db: Database, login: str, password: str) -> Session:
    login = (login or "").strip()
    if not login or not password:
        raise AuthError("Введите логин и пароль.")

    r = check_credentials(db, "member", login, password)
    if r:
        return Session(role="member", user_id=int(r["member_id"]), member_id=int(r["member_id"]),
                       login=r["login"], full_name=r["full_name"])

    r = check_credentials(db, "staff", login, password)
    if r:
        return Session(role="staff", user_id=int(r["account_id"]), account_id=int(r["account_id"]),
                       staff_id=int(r["staff_id"]), staff_role=r["role"],
                       login=r["login"], full_name=r["full_name"], position=r["position"])
    raise AuthError("Неверный логин или пароль.")


def verify_staff_credentials(db: Database, login: str, password: str,
                             current_staff_id: int) -> int | None:
    """Подтверждение стажёра: логин и пароль ДРУГОГО сотрудника.
    Возвращает staff_id подтвердившего или None (нет такого логина, неверный пароль
    или это аккаунт самого current_staff_id). Участники (MEMBER_ACCOUNTS) не подходят."""
    login = (login or "").strip()
    if not login or not password:
        return None
    r = check_credentials(db, "staff", login, password)
    if r is None or int(r["staff_id"]) == int(current_staff_id):
        return None
    return int(r["staff_id"])


# ---------------------------------------------------------------- кабинет участника
def get_member_profile(db: Database, member_id: int, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rows = db.query(
        "SELECT m.member_id, m.full_name, m.phone, m.email, m.reg_date, m.plan_id, "
        "p.name AS plan_name, p.price, p.max_active_rentals, p.duration_days "
        "FROM MEMBERS m LEFT JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id "
        "WHERE m.member_id = ?", (member_id,))
    if not rows:
        raise AuthError("Участник не найден.")
    prof = rows[0]
    prof["sub"] = subscription_info(prof, today)
    return prof


def get_member_rentals(db: Database, member_id: int, today: dt.date | None = None) -> list[dict]:
    """Игры, которые сейчас на руках (аренда без даты возврата).
    Для каждой: due_date (срок возврата), days_left (дней до срока, <0 — просрочено), overdue."""
    today = today or dt.date.today()
    rows = db.query(
        "SELECT r.rental_id, r.rental_date, r.due_date, c.copy_id, c.condition_status, "
        "g.game_id, g.title, g.publisher, g.min_players, g.max_players, "
        "g.avg_duration_min, g.complexity, "
        "s.bookcase, s.shelf_number, s.[row_number] AS row_no "
        "FROM RENTALS r "
        "JOIN COPIES c ON c.copy_id = r.copy_id "
        "JOIN GAMES g ON g.game_id = c.game_id "
        "JOIN SHELVES s ON s.shelf_id = c.shelf_id "
        "WHERE r.member_id = ? AND r.return_date IS NULL "
        "ORDER BY r.rental_date DESC, g.title", (member_id,))
    for r in rows:
        r["place"] = f"Шкаф {r['bookcase']} · Полка {r['shelf_number']} · Ряд {r['row_no']}"
        r["days_left"] = (r["due_date"] - today).days
        r["overdue"] = r["days_left"] < 0
    return rows


def get_catalog(db: Database) -> list[dict]:
    """Игры, у которых есть свободные экземпляры на полке."""
    rows = db.query(
        "SELECT g.game_id, g.title, g.publisher, g.min_players, g.max_players, "
        "g.avg_duration_min, g.complexity, c.condition_status "
        "FROM GAMES g JOIN COPIES c ON c.game_id = g.game_id "
        "WHERE c.is_on_shelf = 1 ORDER BY g.title")
    games: dict[int, dict] = {}
    for r in rows:
        g = games.setdefault(r["game_id"], {
            **{k: r[k] for k in ("game_id", "title", "publisher", "min_players",
                                 "max_players", "avg_duration_min", "complexity")},
            "publisher": r["publisher"] or "—", "conditions": Counter()})
        g["conditions"][r["condition_status"]] += 1
    out = []
    for g in games.values():
        g["copies"] = sum(g["conditions"].values())
        g["conditions_text"] = ", ".join(COND_PLURAL[c] for c in COND_ORDER if g["conditions"][c])
        out.append(g)
    out.sort(key=lambda g: g["title"].lower())
    return out


# ---------------------------------------------------------------- фильтры кабинета участника
class FilterError(ValueError):
    """Некорректное значение в поле фильтра; текст можно показывать пользователю."""


def _int_filter(text, caption: str, lo: int, hi: int) -> int | None:
    t = str(text or "").strip()
    if not t:
        return None
    if not re.fullmatch(r"[0-9]+", t):
        raise FilterError(
            f"«{caption}»: введите целое число. допустимо от {lo} до {hi}."
        )
    n = int(t)
    if not lo <= n <= hi:
        raise FilterError(f"«{caption}»: допустимо от {lo} до {hi}.")
    return n


def _date_filter(text, caption: str) -> dt.date | None:
    t = str(text or "").strip()
    if not t:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            d = dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
        if d.year >= 1900:
            return d
        break
    raise FilterError(f"«{caption}»: введите дату в формате дд.мм.гггг.")


def _like_pattern(text: str) -> str:
    """«%текст%» с экранированием \\ % _ [ (в запросе стоит ESCAPE '\\')."""
    for ch in ("\\", "%", "_", "["):
        text = text.replace(ch, "\\" + ch)
    return f"%{text}%"


def get_categories(db: Database) -> list[dict]:
    """Категории игр для выпадающего списка фильтра."""
    return db.query("SELECT category_id, name FROM CATEGORIES ORDER BY name")


def search_shelf_copies(db: Database, f: dict | None = None) -> list[dict]:
    """Экземпляры на полке (COPIES.is_on_shelf = 1) с фильтрами и позицией хранения.

    f — «сырые» значения полей формы (строки; пустое = фильтр не задан):
      title      часть названия (поиск без учёта регистра зависит от сортировки БД)
      players    число игроков: игра подходит, если min_players <= N <= max_players
      dur_from, dur_to   среднее время партии, мин (границы включительно)
      complexity 1..5 (точное значение)
      category   CATEGORIES.category_id
      condition  new | good | worn | damaged
    Текст запроса собирается только из фиксированных фрагментов, значения идут параметрами «?».
    Неверное значение -> FilterError."""
    f = f or {}
    title = str(f.get("title") or "").strip()
    players = _int_filter(f.get("players"), "Число игроков", 1, 99)
    dur_from = _int_filter(f.get("dur_from"), "Время от", 1, 32767)
    dur_to = _int_filter(f.get("dur_to"), "Время до", 1, 32767)
    complexity = _int_filter(f.get("complexity"), "Сложность", 1, 5)
    category = _int_filter(f.get("category"), "Категория", 1, 2_147_483_647)
    condition = str(f.get("condition") or "").strip()
    if condition and condition not in COND_ORDER:
        raise FilterError("«Состояние»: неизвестное значение.")
    if dur_from is not None and dur_to is not None and dur_from > dur_to:
        raise FilterError("«Время»: значение «от» больше значения «до».")

    where, params = ["c.is_on_shelf = 1"], []
    if title:
        where.append("g.title LIKE ? ESCAPE '\\'")
        params.append(_like_pattern(title))
    if players is not None:
        where.append("g.min_players <= ? AND g.max_players >= ?")
        params += [players, players]
    if dur_from is not None:
        where.append("g.avg_duration_min >= ?")
        params.append(dur_from)
    if dur_to is not None:
        where.append("g.avg_duration_min <= ?")
        params.append(dur_to)
    if complexity is not None:
        where.append("g.complexity = ?")
        params.append(complexity)
    if category is not None:
        where.append("EXISTS (SELECT 1 FROM GAME_CATEGORIES gc "
                     "WHERE gc.game_id = g.game_id AND gc.category_id = ?)")
        params.append(category)
    if condition:
        where.append("c.condition_status = ?")
        params.append(condition)

    rows = db.query(
        "SELECT c.copy_id, c.condition_status, g.game_id, g.title, g.publisher, "
        "g.min_players, g.max_players, g.avg_duration_min, g.complexity, "
        "s.bookcase, s.shelf_number, s.[row_number] AS row_no "
        "FROM COPIES c "
        "JOIN GAMES g ON g.game_id = c.game_id "
        "LEFT JOIN SHELVES s ON s.shelf_id = c.shelf_id "
        "WHERE " + " AND ".join(where) + " "
        "ORDER BY g.title, s.bookcase, s.shelf_number, s.[row_number], c.copy_id", params)
    if not rows:
        return rows
    cats: dict[int, list[str]] = {}
    for r in db.query("SELECT gc.game_id, cat.name FROM GAME_CATEGORIES gc "
                      "JOIN CATEGORIES cat ON cat.category_id = gc.category_id ORDER BY cat.name"):
        cats.setdefault(r["game_id"], []).append(r["name"])
    for r in rows:
        r["categories_text"] = ", ".join(cats.get(r["game_id"], [])) or "—"
        r["condition_text"] = COND_SINGLE.get(r["condition_status"], r["condition_status"])
        r["place"] = (f"Шкаф {r['bookcase']} · Полка {r['shelf_number']} · Ряд {r['row_no']}"
                      if r["bookcase"] is not None else "—")
    return rows


def get_member_tournament_games(db: Database, member_id: int,
                                today: dt.date | None = None) -> list[dict]:
    """Игры, в турнирах по которым участвовал участник (для списка фильтра)."""
    today = today or dt.date.today()
    return db.query(
        "SELECT DISTINCT g.game_id, g.title FROM TOURNAMENT_PARTICIPANTS tp "
        "JOIN TOURNAMENTS t ON t.tournament_id = tp.tournament_id "
        "JOIN GAMES g ON g.game_id = t.game_id "
        "WHERE tp.member_id = ? AND t.event_date <= ? ORDER BY g.title", (member_id, today))


def search_member_tournaments(db: Database, member_id: int, f: dict | None = None,
                              today: dt.date | None = None) -> list[dict]:
    """Прошедшие турниры участника с занятым местом; f — «сырые» значения полей формы:
      game       GAMES.game_id
      date_from, date_to   дата турнира (дд.мм.гггг), границы включительно
      place      число (точное место) | prize (1–3) | rest (4 и ниже) | none (место не записано)
    Реальное число участников считается по данным. Неверное значение -> FilterError."""
    today = today or dt.date.today()
    f = f or {}
    game = _int_filter(f.get("game"), "Игра", 1, 2_147_483_647)
    d_from = _date_filter(f.get("date_from"), "Дата с")
    d_to = _date_filter(f.get("date_to"), "Дата по")
    if d_from and d_to and d_from > d_to:
        raise FilterError("«Дата»: начало диапазона позже его конца.")
    place = str(f.get("place") or "").strip()
    place_n = None if place in ("", "prize", "rest", "none") else _int_filter(place, "Место", 1, 32767)
    if place not in ("", "prize", "rest", "none") and place_n is None:
        raise FilterError("«Место»: неизвестное значение.")

    where, params = ["tp.member_id = ?", "t.event_date <= ?"], [member_id, today]
    if game is not None:
        where.append("t.game_id = ?")
        params.append(game)
    if d_from:
        where.append("t.event_date >= ?")
        params.append(d_from)
    if d_to:
        where.append("t.event_date <= ?")
        params.append(d_to)
    if place == "prize":
        where.append("tp.place BETWEEN ? AND ?")
        params += [1, 3]
    elif place == "rest":
        where.append("tp.place > ?")
        params.append(3)
    elif place == "none":
        where.append("tp.place IS NULL")
    elif place_n is not None:
        where.append("tp.place = ?")
        params.append(place_n)
    return db.query(
        "SELECT t.tournament_id, t.event_date, t.location, t.max_participants, "
        "g.game_id, g.title AS game_title, tp.place, "
        "(SELECT COUNT(*) FROM TOURNAMENT_PARTICIPANTS x "
        " WHERE x.tournament_id = t.tournament_id) AS real_participants "
        "FROM TOURNAMENT_PARTICIPANTS tp "
        "JOIN TOURNAMENTS t ON t.tournament_id = tp.tournament_id "
        "JOIN GAMES g ON g.game_id = t.game_id "
        "WHERE " + " AND ".join(where) + " "
        "ORDER BY t.event_date DESC, g.title", params)


def get_member_tournaments(db: Database, member_id: int, today: dt.date | None = None) -> list[dict]:
    """Все прошедшие турниры участника без фильтров (Обзор)."""
    return search_member_tournaments(db, member_id, None, today)
