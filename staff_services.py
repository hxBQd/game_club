"""Бизнес-логика рабочего места персонала: выдача и возврат игр, участники, игры, копии, турниры, тарифы.

Формы (ui/) обращаются только сюда. Нарушение правил -> StaffError с понятным текстом,
проблемы СУБД -> db.DatabaseError. Все изменения нескольких таблиц идут одной транзакцией (db.run).
"""
from __future__ import annotations

import datetime as dt
from collections import Counter

import config
import services
from db import Database


class StaffError(Exception):
    """Действие нарушает правило клуба; текст показывается пользователю как есть."""


# ---------------------------------------------------------------- права
# Что разрешено роли. Сейчас реализован только директор (он может всё). Когда решите, что умеют остальные роли,
# достаточно добавить сюда строки — интерфейс уже скрывает кнопки по этим правам:
#   rent        — выдача/возврат/правка аренд      games — игры и копии (в т.ч. перемещение по полкам)
#   tournaments — турниры, участники, места         plans — тарифные планы
ROLE_CAPS: dict[str, set[str]] = {
    "director": {"rent", "games", "tournaments", "plans"},
}


def can(session, cap: str) -> bool:
    return cap in ROLE_CAPS.get(session.staff_role, set())


# ---------------------------------------------------------------- мелочи
def short_name(full_name: str | None) -> str:
    """«Сидоров Пётр Николаевич» -> «Сидоров П. Н.»"""
    parts = (full_name or "").split()
    if len(parts) < 2:
        return full_name or "—"
    return " ".join([parts[0]] + [p[0] + "." for p in parts[1:3]])


def _f(x) -> float:
    return 0.0 if x is None else float(x)


def _one(db: Database, sql: str, params=()):
    rows = db.query(sql, params)
    return rows[0] if rows else None


def _count(db: Database, sql: str, params=()) -> int:
    return int(db.query(sql, params)[0]["n"])


# ================================================================ участники
_MEMBER_SQL = ("SELECT m.member_id, m.full_name, m.phone, m.email, m.reg_date, m.plan_id, "
               "p.name AS plan_name, p.price, p.max_active_rentals, p.duration_days "
               "FROM MEMBERS m LEFT JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id")


def _decorate_members(db: Database, rows: list[dict], today: dt.date) -> list[dict]:
    counts = {r["member_id"]: int(r["n"]) for r in db.query(
        "SELECT member_id, COUNT(*) AS n FROM RENTALS WHERE return_date IS NULL GROUP BY member_id")}
    for r in rows:
        sub = services.subscription_info(r, today)
        r["sub"] = sub
        r["plan_label"] = sub["plan_name"]                    # 'expired', если подписка кончилась
        r["on_hands"] = counts.get(r["member_id"], 0)
        r["free_slots"] = max(0, sub["max_rentals"] - r["on_hands"])
        r["sub_until"] = sub["end_date"]
    return rows


def list_members(db: Database, today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    return _decorate_members(db, db.query(_MEMBER_SQL + " ORDER BY m.member_id"), today)


def get_member(db: Database, member_id: int, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rows = _decorate_members(db, db.query(_MEMBER_SQL + " WHERE m.member_id = ?", (member_id,)), today)
    if not rows:
        raise StaffError("Участник не найден.")
    return rows[0]


# ================================================================ полки и копии
def list_shelves(db: Database) -> list[dict]:
    return db.query("SELECT shelf_id, bookcase, shelf_number, [row_number] AS row_no FROM SHELVES "
                    "ORDER BY bookcase, shelf_number, [row_number]")


def find_shelf(shelves: list[dict], bookcase, shelf_number, row_no) -> int:
    for s in shelves:
        if s["bookcase"] == bookcase and s["shelf_number"] == shelf_number and s["row_no"] == row_no:
            return s["shelf_id"]
    raise StaffError(f"Такой ячейки нет в базе: шкаф {bookcase}, полка {shelf_number}, ряд {row_no}.")


def shelf_occupants(db: Database, shelf_id: int) -> list[dict]:
    return db.query("SELECT c.copy_id, g.title FROM COPIES c JOIN GAMES g ON g.game_id = c.game_id "
                    "WHERE c.shelf_id = ?", (shelf_id,))


def list_copies(db: Database, only_free: bool = False) -> list[dict]:
    rows = db.query(
        "SELECT c.copy_id, c.game_id, g.title, c.condition_status, c.purchase_date, c.is_on_shelf, c.shelf_id, "
        "s.bookcase, s.shelf_number, s.[row_number] AS row_no "
        "FROM COPIES c JOIN GAMES g ON g.game_id = c.game_id JOIN SHELVES s ON s.shelf_id = c.shelf_id"
        + (" WHERE c.is_on_shelf = 1" if only_free else "") + " ORDER BY c.copy_id")
    held = {r["copy_id"]: r for r in db.query(
        "SELECT r.copy_id, r.rental_date, r.due_date, m.member_id, m.full_name AS member_name "
        "FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id WHERE r.return_date IS NULL")}
    for r in rows:
        r["on_shelf"] = bool(r["is_on_shelf"])
        r["holder"] = held.get(r["copy_id"])
        r["holder_name"] = r["holder"]["member_name"] if r["holder"] else "—"
        r["status"] = "На полке" if r["on_shelf"] else "На руках"
        r["cond_text"] = services.COND_SINGLE.get(r["condition_status"], r["condition_status"])
        r["place"] = f"Шкаф {r['bookcase']} · Полка {r['shelf_number']} · Ряд {r['row_no']}"
    return rows


def save_copy(db: Database, copy_id: int | None, v: dict, today: dt.date | None = None) -> None:
    """v: game_id, shelf_id, condition_status, purchase_date."""
    today = today or dt.date.today()
    if v["condition_status"] not in services.COND_ORDER:
        raise StaffError("Неизвестное состояние копии.")
    if v["purchase_date"] > today:
        raise StaffError("Дата покупки не может быть в будущем.")
    if not _one(db, "SELECT game_id FROM GAMES WHERE game_id = ?", (v["game_id"],)):
        raise StaffError("Игра не найдена.")
    if copy_id is None:
        db.run([("INSERT INTO COPIES (game_id, shelf_id, condition_status, purchase_date, is_on_shelf) "
                 "VALUES (?, ?, ?, ?, 1)",
                 (v["game_id"], v["shelf_id"], v["condition_status"], v["purchase_date"]))])
        return
    cur = _one(db, "SELECT game_id, is_on_shelf FROM COPIES WHERE copy_id = ?", (copy_id,))
    if not cur:
        raise StaffError("Копия не найдена (возможно, уже удалена).")
    if cur["game_id"] != v["game_id"] and not bool(cur["is_on_shelf"]):
        raise StaffError("Нельзя менять игру у копии, которая сейчас на руках. Сначала примите возврат.")
    db.run([("UPDATE COPIES SET game_id = ?, shelf_id = ?, condition_status = ?, purchase_date = ? "
             "WHERE copy_id = ?",
             (v["game_id"], v["shelf_id"], v["condition_status"], v["purchase_date"], copy_id))])


def copy_history_count(db: Database, copy_id: int) -> int:
    return _count(db, "SELECT COUNT(*) AS n FROM RENTALS WHERE copy_id = ?", (copy_id,))


def delete_copy(db: Database, copy_id: int, with_history: bool = False) -> None:
    if _count(db, "SELECT COUNT(*) AS n FROM RENTALS WHERE copy_id = ? AND return_date IS NULL", (copy_id,)):
        raise StaffError("Копия сейчас на руках у участника. Сначала примите возврат.")
    ops = []
    if copy_history_count(db, copy_id):
        if not with_history:
            raise StaffError("У копии есть история аренд — удалить можно только вместе с ней.")
        ops.append(("DELETE FROM RENTALS WHERE copy_id = ?", (copy_id,)))
    ops.append(("DELETE FROM COPIES WHERE copy_id = ?", (copy_id,)))
    db.run(ops)


# ================================================================ игры
def list_games(db: Database) -> list[dict]:
    games = db.query("SELECT game_id, title, publisher, min_players, max_players, avg_duration_min, complexity "
                     "FROM GAMES ORDER BY title")
    total, free, cond = Counter(), Counter(), {}
    for c in db.query("SELECT game_id, condition_status, is_on_shelf FROM COPIES"):
        total[c["game_id"]] += 1
        if bool(c["is_on_shelf"]):
            free[c["game_id"]] += 1
            cond.setdefault(c["game_id"], Counter())[c["condition_status"]] += 1
    for g in games:
        g["publisher"] = g["publisher"] or "—"
        g["copies_total"] = total[g["game_id"]]
        g["copies"] = free[g["game_id"]]                        # «свободно» — так ждёт ui.dialogs.GameDialog
        g["conditions"] = cond.get(g["game_id"], Counter())
    return games


def save_game(db: Database, game_id: int | None, v: dict) -> None:
    """v: title, publisher, min_players, max_players, avg_duration_min, complexity."""
    title = (v["title"] or "").strip()
    if not title:
        raise StaffError("Введите название игры.")
    if v["min_players"] < 1:
        raise StaffError("Минимум игроков — не меньше 1.")
    if v["max_players"] < v["min_players"]:
        raise StaffError("Максимум игроков не может быть меньше минимума.")
    if not 1 <= v["complexity"] <= 5:
        raise StaffError("Сложность — число от 1 до 5.")
    if v["avg_duration_min"] is not None and v["avg_duration_min"] <= 0:
        raise StaffError("Время партии должно быть положительным (или оставьте поле пустым).")
    for g in db.query("SELECT game_id, title FROM GAMES"):
        if g["title"].strip().lower() == title.lower() and g["game_id"] != game_id:
            raise StaffError(f"Игра «{g['title']}» уже есть в каталоге.")
    params = (title, (v["publisher"] or None), v["min_players"], v["max_players"],
              v["avg_duration_min"], v["complexity"])
    if game_id is None:
        db.run([("INSERT INTO GAMES (title, publisher, min_players, max_players, avg_duration_min, complexity) "
                 "VALUES (?, ?, ?, ?, ?, ?)", params)])
    else:
        db.run([("UPDATE GAMES SET title = ?, publisher = ?, min_players = ?, max_players = ?, "
                 "avg_duration_min = ?, complexity = ? WHERE game_id = ?", params + (game_id,))])


def delete_game(db: Database, game_id: int) -> None:
    n = _count(db, "SELECT COUNT(*) AS n FROM COPIES WHERE game_id = ?", (game_id,))
    if n:
        raise StaffError(f"У игры есть копии ({n} шт.). Сначала удалите копии.")
    n = _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENTS WHERE game_id = ?", (game_id,))
    if n:
        raise StaffError(f"Игра указана в турнирах ({n} шт.). Сначала удалите или измените эти турниры.")
    db.run([("DELETE FROM GAMES WHERE game_id = ?", (game_id,))])


# ================================================================ аренды
def list_rentals(db: Database, today: dt.date | None = None, member_id: int | None = None) -> list[dict]:
    today = today or dt.date.today()
    rows = db.query(
        "SELECT r.rental_id, r.copy_id, r.member_id, r.staff_id, r.rental_date, r.due_date, r.return_date, "
        "r.fine_amount, m.full_name AS member_name, g.game_id, g.title AS game_title, st.full_name AS staff_name "
        "FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id "
        "JOIN COPIES c ON c.copy_id = r.copy_id JOIN GAMES g ON g.game_id = c.game_id "
        "LEFT JOIN STAFF st ON st.staff_id = r.staff_id"
        + (" WHERE r.member_id = ?" if member_id is not None else "")
        + " ORDER BY r.rental_date DESC, r.rental_id DESC",
        (member_id,) if member_id is not None else ())
    for r in rows:
        r["fine_amount"] = _f(r["fine_amount"])
        r["staff_short"] = short_name(r["staff_name"])
        if r["return_date"] is not None:
            r["status"], r["overdue_days"] = "Возвращена", 0
        elif r["due_date"] < today:
            r["status"], r["overdue_days"] = "Просрочена", (today - r["due_date"]).days
        else:
            r["status"], r["overdue_days"] = "На руках", 0
    return rows


def suggested_fine(due_date: dt.date, return_date: dt.date) -> float:
    return max(0, (return_date - due_date).days) * config.FINE_PER_DAY


def issue_rental(db: Database, session, member_id: int, copy_id: int, due_date: dt.date,
                 today: dt.date | None = None) -> None:
    """Выдача игры. Правила: подписка активна, лимит тарифа не исчерпан, копия на полке,
    срок возврата — не в прошлом и не позже конца подписки."""
    today = today or dt.date.today()
    if not session.staff_id:
        raise StaffError("Не удалось определить сотрудника для записи об аренде.")
    m = get_member(db, member_id, today)
    sub = m["sub"]
    if not sub["active"]:
        raise StaffError(f"У участника «{m['full_name']}» нет активной подписки — игру выдать нельзя.")
    if m["free_slots"] <= 0:
        raise StaffError(f"Лимит тарифа «{sub['plan_name']}» исчерпан: на руках {m['on_hands']} "
                         f"из {sub['max_rentals']}.")
    copy = _one(db, "SELECT copy_id, is_on_shelf FROM COPIES WHERE copy_id = ?", (copy_id,))
    if not copy:
        raise StaffError("Копия не найдена.")
    if not bool(copy["is_on_shelf"]):
        raise StaffError("Эта копия сейчас не на полке (уже выдана).")
    if due_date < today:
        raise StaffError("Срок возврата не может быть в прошлом.")
    if due_date > sub["end_date"]:
        raise StaffError(f"Срок возврата не может быть позже окончания подписки ({sub['end_date']:%d.%m.%Y}).")
    db.run([("INSERT INTO RENTALS (copy_id, member_id, staff_id, rental_date, due_date, fine_amount) "
             "VALUES (?, ?, ?, ?, ?, 0)", (copy_id, member_id, session.staff_id, today, due_date)),
            ("UPDATE COPIES SET is_on_shelf = 0 WHERE copy_id = ?", (copy_id,))])


def _get_rental(db: Database, rental_id: int) -> dict:
    r = _one(db, "SELECT rental_id, copy_id, member_id, rental_date, due_date, return_date, fine_amount "
                 "FROM RENTALS WHERE rental_id = ?", (rental_id,))
    if not r:
        raise StaffError("Запись об аренде не найдена (возможно, уже удалена).")
    return r


def return_rental(db: Database, rental_id: int, return_date: dt.date, fine: float | None,
                  today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    r = _get_rental(db, rental_id)
    if r["return_date"] is not None:
        raise StaffError("Эта игра уже возвращена.")
    if return_date < r["rental_date"]:
        raise StaffError("Дата возврата раньше даты выдачи.")
    if return_date > today:
        raise StaffError("Дата возврата не может быть в будущем.")
    fine = fine or 0
    if fine < 0:
        raise StaffError("Штраф не может быть отрицательным.")
    db.run([("UPDATE RENTALS SET return_date = ?, fine_amount = ? WHERE rental_id = ?",
             (return_date, fine, rental_id)),
            ("UPDATE COPIES SET is_on_shelf = 1 WHERE copy_id = ?", (r["copy_id"],))])


def update_rental(db: Database, rental_id: int, due_date: dt.date, return_date: dt.date | None,
                  fine: float | None, today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    r = _get_rental(db, rental_id)
    if due_date < r["rental_date"]:
        raise StaffError("Срок возврата раньше даты выдачи.")
    if return_date is not None:
        if return_date < r["rental_date"]:
            raise StaffError("Дата возврата раньше даты выдачи.")
        if return_date > today:
            raise StaffError("Дата возврата не может быть в будущем.")
    fine = fine or 0
    if fine < 0:
        raise StaffError("Штраф не может быть отрицательным.")
    ops = [("UPDATE RENTALS SET due_date = ?, return_date = ?, fine_amount = ? WHERE rental_id = ?",
            (due_date, return_date, fine, rental_id))]
    was_open, now_open = r["return_date"] is None, return_date is None
    if was_open and not now_open:
        ops.append(("UPDATE COPIES SET is_on_shelf = 1 WHERE copy_id = ?", (r["copy_id"],)))
    elif now_open and not was_open:
        if _count(db, "SELECT COUNT(*) AS n FROM RENTALS WHERE copy_id = ? AND return_date IS NULL "
                      "AND rental_id <> ?", (r["copy_id"], rental_id)):
            raise StaffError("Эта копия уже выдана по другой записи — вернуть её «на руки» нельзя.")
        ops.append(("UPDATE COPIES SET is_on_shelf = 0 WHERE copy_id = ?", (r["copy_id"],)))
    db.run(ops)


def delete_rental(db: Database, rental_id: int) -> None:
    r = _get_rental(db, rental_id)
    ops = [("DELETE FROM RENTALS WHERE rental_id = ?", (rental_id,))]
    if r["return_date"] is None:                                 # игра была на руках — возвращаем копию на полку
        ops.append(("UPDATE COPIES SET is_on_shelf = 1 WHERE copy_id = ?", (r["copy_id"],)))
    db.run(ops)


# ================================================================ турниры
def list_tournaments(db: Database, today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    rows = db.query(
        "SELECT t.tournament_id, t.game_id, g.title AS game_title, t.event_date, t.location, t.max_participants, "
        "(SELECT COUNT(*) FROM TOURNAMENT_PARTICIPANTS x WHERE x.tournament_id = t.tournament_id) AS participants "
        "FROM TOURNAMENTS t JOIN GAMES g ON g.game_id = t.game_id ORDER BY t.event_date DESC, t.tournament_id DESC")
    for r in rows:
        r["participants"] = int(r["participants"])
        r["location"] = r["location"] or ""
        r["status"] = "Предстоит" if r["event_date"] > today else "Прошёл"
    return rows


def save_tournament(db: Database, tournament_id: int | None, v: dict) -> None:
    """v: game_id, event_date, location, max_participants."""
    if v["max_participants"] < 1:
        raise StaffError("Максимум участников — не меньше 1.")
    if not _one(db, "SELECT game_id FROM GAMES WHERE game_id = ?", (v["game_id"],)):
        raise StaffError("Игра не найдена.")
    params = (v["game_id"], v["event_date"], (v["location"] or None), v["max_participants"])
    if tournament_id is None:
        db.run([("INSERT INTO TOURNAMENTS (game_id, event_date, location, max_participants) "
                 "VALUES (?, ?, ?, ?)", params)])
        return
    n = _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,))
    if v["max_participants"] < n:
        raise StaffError(f"В турнире уже {n} участников — максимум не может быть меньше.")
    db.run([("UPDATE TOURNAMENTS SET game_id = ?, event_date = ?, location = ?, max_participants = ? "
             "WHERE tournament_id = ?", params + (tournament_id,))])


def delete_tournament(db: Database, tournament_id: int) -> None:
    db.run([("DELETE FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,)),
            ("DELETE FROM TOURNAMENTS WHERE tournament_id = ?", (tournament_id,))])


def list_participants(db: Database, tournament_id: int) -> list[dict]:
    return db.query(
        "SELECT tp.member_id, m.full_name, m.phone, m.email, tp.place "
        "FROM TOURNAMENT_PARTICIPANTS tp JOIN MEMBERS m ON m.member_id = tp.member_id "
        "WHERE tp.tournament_id = ? "
        "ORDER BY CASE WHEN tp.place IS NULL THEN 1 ELSE 0 END, tp.place, m.full_name", (tournament_id,))


def add_participant(db: Database, tournament_id: int, member_id: int) -> None:
    t = _one(db, "SELECT max_participants FROM TOURNAMENTS WHERE tournament_id = ?", (tournament_id,))
    if not t:
        raise StaffError("Турнир не найден (возможно, удалён).")
    if _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND member_id = ?",
              (tournament_id, member_id)):
        raise StaffError("Этот участник уже записан на турнир.")
    n = _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,))
    if n >= int(t["max_participants"]):
        raise StaffError(f"Мест больше нет: записано {n} из {t['max_participants']}.")
    db.run([("INSERT INTO TOURNAMENT_PARTICIPANTS (tournament_id, member_id, place) VALUES (?, ?, NULL)",
             (tournament_id, member_id))])


def remove_participant(db: Database, tournament_id: int, member_id: int) -> None:
    db.run([("DELETE FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND member_id = ?",
             (tournament_id, member_id))])


def set_place(db: Database, tournament_id: int, member_id: int, place: int | None) -> None:
    """Назначить место (None — снять). Место уникально в турнире и не больше числа участников."""
    if place is not None:
        n = _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,))
        if not 1 <= place <= n:
            raise StaffError(f"Место должно быть от 1 до {n} (по числу участников).")
        other = _one(db, "SELECT m.full_name FROM TOURNAMENT_PARTICIPANTS tp JOIN MEMBERS m ON m.member_id = tp.member_id "
                         "WHERE tp.tournament_id = ? AND tp.place = ? AND tp.member_id <> ?",
                     (tournament_id, place, member_id))
        if other:
            raise StaffError(f"Место {place} уже занято: {other['full_name']}. Сначала измените его.")
    db.run([("UPDATE TOURNAMENT_PARTICIPANTS SET place = ? WHERE tournament_id = ? AND member_id = ?",
             (place, tournament_id, member_id))])


# ================================================================ тарифные планы
def list_plans(db: Database) -> list[dict]:
    rows = db.query("SELECT p.plan_id, p.name, p.price, p.max_active_rentals, p.duration_days, "
                    "(SELECT COUNT(*) FROM MEMBERS m WHERE m.plan_id = p.plan_id) AS members "
                    "FROM MEMBERSHIP_PLANS p ORDER BY p.price, p.plan_id")
    for r in rows:
        r["price"], r["members"] = _f(r["price"]), int(r["members"])
    return rows


def save_plan(db: Database, plan_id: int | None, v: dict) -> None:
    """v: name, price, max_active_rentals, duration_days."""
    name = (v["name"] or "").strip()
    if not name:
        raise StaffError("Введите название тарифа.")
    if v["price"] < 0:
        raise StaffError("Цена не может быть отрицательной.")
    if v["max_active_rentals"] < 1:
        raise StaffError("Максимум игр на руках — не меньше 1.")
    if v["duration_days"] < 1:
        raise StaffError("Длительность — не меньше 1 дня.")
    for p in db.query("SELECT plan_id, name FROM MEMBERSHIP_PLANS"):
        if p["name"].strip().lower() == name.lower() and p["plan_id"] != plan_id:
            raise StaffError(f"Тариф «{p['name']}» уже существует.")
    params = (name, v["price"], v["max_active_rentals"], v["duration_days"])
    if plan_id is None:
        db.run([("INSERT INTO MEMBERSHIP_PLANS (name, price, max_active_rentals, duration_days) "
                 "VALUES (?, ?, ?, ?)", params)])
    else:
        db.run([("UPDATE MEMBERSHIP_PLANS SET name = ?, price = ?, max_active_rentals = ?, duration_days = ? "
                 "WHERE plan_id = ?", params + (plan_id,))])


def delete_plan(db: Database, plan_id: int) -> None:
    n = _count(db, "SELECT COUNT(*) AS n FROM MEMBERS WHERE plan_id = ?", (plan_id,))
    if n:
        raise StaffError(f"Этот тариф сейчас у {n} участников — удалить нельзя.")
    db.run([("DELETE FROM MEMBERSHIP_PLANS WHERE plan_id = ?", (plan_id,))])


# ================================================================ персонал и обзор
def list_staff(db: Database) -> list[dict]:
    return db.query("SELECT staff_id, full_name, position, hire_date FROM STAFF ORDER BY staff_id")


def get_overview(db: Database, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rentals = list_rentals(db, today)
    open_ = [r for r in rentals if r["return_date"] is None]
    overdue = sorted((r for r in open_ if r["status"] == "Просрочена"), key=lambda r: r["due_date"])
    members = list_members(db, today)
    upcoming = sorted((t for t in list_tournaments(db, today) if t["status"] == "Предстоит"),
                      key=lambda t: t["event_date"])
    return {
        "on_hands": len(open_), "overdue": overdue,
        "members": len(members), "members_active": sum(1 for m in members if m["sub"]["active"]),
        "copies": _count(db, "SELECT COUNT(*) AS n FROM COPIES"),
        "copies_free": _count(db, "SELECT COUNT(*) AS n FROM COPIES WHERE is_on_shelf = 1"),
        "games": _count(db, "SELECT COUNT(*) AS n FROM GAMES"),
        "upcoming": upcoming[:4],
    }
