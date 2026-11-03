"""Бизнес-логика рабочего места персонала: выдача и возврат игр, участники, игры, копии, турниры, тарифы.

Формы (ui/) обращаются только сюда. Нарушение правил -> StaffError с понятным текстом,
проблемы СУБД -> db.DatabaseError. Все изменения нескольких таблиц идут одной транзакцией (db.run).

Каталог (игры, категории, копии, размещение), турниры (турниры, участники, места) и тарифы (plans_edit)
тоже проверяют права САМИ (permissions.can через _require).
Аренды (выдача, возврат, правка, удаление) проверяют права САМИ (permissions.rent_mode): стажёру функция
не даст записать в БД без confirmed_by — staff_id директора/менеджера, прошедшего confirm_by_staff().
"""
from __future__ import annotations

import datetime as dt
import math
from collections import Counter
from decimal import Decimal

import config
import permissions
import services
from db import Database


class StaffError(Exception):
    """Действие нарушает правило клуба; текст показывается пользователю как есть."""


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
               "p.name AS plan_name, p.price, p.max_active_rentals, p.duration_days, "
               "p.max_days_for_rent, p.fine_per_day "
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
        r["max_days"] = None if r["max_days_for_rent"] is None else int(r["max_days_for_rent"])
        r["fine_rate"] = None if r["fine_per_day"] is None else _f(r["fine_per_day"])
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


# ================================================================ права каталога
def _require(session, action: str) -> None:
    """Проверка права внутри сервиса (а не только скрытие кнопок): permissions.can(session, action)."""
    if not permissions.can(session, action):
        raise StaffError("У вашей роли нет права на это действие.")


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


def list_copies(db: Database, only_free: bool = False, rentable: bool = False) -> list[dict]:
    """only_free — только стоящие на полке; rentable — на полке И не damaged (то, что можно выдать)."""
    only_free = only_free or rentable
    rows = db.query(
        "SELECT c.copy_id, c.game_id, g.title, c.condition_status, c.purchase_date, c.is_on_shelf, c.shelf_id, "
        "s.bookcase, s.shelf_number, s.[row_number] AS row_no "
        "FROM COPIES c JOIN GAMES g ON g.game_id = c.game_id JOIN SHELVES s ON s.shelf_id = c.shelf_id"
        + (" WHERE c.is_on_shelf = 1" if only_free else "")
        + (" AND c.condition_status <> 'damaged'" if rentable else "") + " ORDER BY c.copy_id")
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


def save_copy(db: Database, session, copy_id: int | None, v: dict, today: dt.date | None = None) -> None:
    """v: game_id, shelf_id, condition_status, purchase_date.
    Права (permissions): copies_edit — добавить копию / сменить игру, состояние, дату покупки;
    shelves_edit — сменить размещение (шкаф/полка/ряд). Размещение — только существующая ячейка SHELVES
    (сетка 4×4×8 готова; новые ячейки не создаются)."""
    today = today or dt.date.today()
    if not (permissions.can(session, "copies_edit") or permissions.can(session, "shelves_edit")):
        raise StaffError("У вашей роли нет права на это действие.")
    if v["condition_status"] not in services.COND_ORDER:
        raise StaffError("Неизвестное состояние копии.")
    if v["purchase_date"] > today:
        raise StaffError("Дата покупки не может быть в будущем.")
    if not _one(db, "SELECT game_id FROM GAMES WHERE game_id = ?", (v["game_id"],)):
        raise StaffError("Игра не найдена (возможно, уже удалена).")
    if not _one(db, "SELECT shelf_id FROM SHELVES WHERE shelf_id = ?", (v["shelf_id"],)):
        raise StaffError("Такой ячейки нет в базе.")
    if copy_id is None:
        _require(session, "copies_edit")
        db.run([("INSERT INTO COPIES (game_id, shelf_id, condition_status, purchase_date, is_on_shelf) "
                 "VALUES (?, ?, ?, ?, 1)",
                 (v["game_id"], v["shelf_id"], v["condition_status"], v["purchase_date"]))])
        return
    cur = _one(db, "SELECT game_id, shelf_id, condition_status, purchase_date, is_on_shelf "
                   "FROM COPIES WHERE copy_id = ?", (copy_id,))
    if not cur:
        raise StaffError("Копия не найдена (возможно, уже удалена).")
    moved = cur["shelf_id"] != v["shelf_id"]
    changed = (cur["game_id"], cur["condition_status"], cur["purchase_date"]) != \
              (v["game_id"], v["condition_status"], v["purchase_date"])
    if moved:
        _require(session, "shelves_edit")
    if changed:
        _require(session, "copies_edit")
    if cur["game_id"] != v["game_id"] and not bool(cur["is_on_shelf"]):
        raise StaffError("Нельзя менять игру у копии, которая сейчас на руках. Сначала примите возврат.")
    if not moved and not changed:
        return
    db.run([("UPDATE COPIES SET game_id = ?, shelf_id = ?, condition_status = ?, purchase_date = ? "
             "WHERE copy_id = ?",
             (v["game_id"], v["shelf_id"], v["condition_status"], v["purchase_date"], copy_id))])


def copy_history_count(db: Database, copy_id: int) -> int:
    return _count(db, "SELECT COUNT(*) AS n FROM RENTALS WHERE copy_id = ?", (copy_id,))


def copy_history_fines(db: Database, copy_id: int) -> float:
    """Сумма штрафов в истории аренд копии (для предупреждения перед удалением)."""
    r = _one(db, "SELECT COALESCE(SUM(fine_amount), 0) AS s FROM RENTALS WHERE copy_id = ?", (copy_id,))
    return _f(r["s"]) if r else 0.0


def delete_copy(db: Database, session, copy_id: int, with_history: bool = False) -> int:
    """Удаляет копию, только если она в клубе (не на руках). История её аренд удаляется каскадом
    в той же транзакции — но только при with_history=True. Возвращает число удалённых записей аренды."""
    _require(session, "copies_edit")
    cp = _one(db, "SELECT c.copy_id, g.title FROM COPIES c JOIN GAMES g ON g.game_id = c.game_id "
                  "WHERE c.copy_id = ?", (copy_id,))
    if not cp:
        raise StaffError("Копия не найдена (возможно, уже удалена).")
    holder = _one(db, "SELECT m.full_name FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id "
                      "WHERE r.copy_id = ? AND r.return_date IS NULL", (copy_id,))
    if holder:
        raise StaffError(f"Копия № {copy_id} («{cp['title']}») сейчас на руках у участника «{holder['full_name']}». "
                         "Удалить можно только копию, которая находится в клубе: сначала примите возврат.")
    n = copy_history_count(db, copy_id)
    ops = []
    if n:
        if not with_history:
            raise StaffError(f"У копии есть история аренд ({n} зап.) — удалить можно только вместе с ней.")
        ops.append(("DELETE FROM RENTALS WHERE copy_id = ?", (copy_id,)))
    ops.append(("DELETE FROM COPIES WHERE copy_id = ?", (copy_id,)))
    db.run(ops)
    return n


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
    cats: dict[int, list[tuple[int, str]]] = {}
    for r in db.query("SELECT gc.game_id, c.category_id, c.name FROM GAME_CATEGORIES gc "
                      "JOIN CATEGORIES c ON c.category_id = gc.category_id ORDER BY c.name"):
        cats.setdefault(r["game_id"], []).append((r["category_id"], r["name"]))
    for g in games:
        g["publisher"] = g["publisher"] or "—"
        g["copies_total"] = total[g["game_id"]]
        g["copies"] = free[g["game_id"]]                        # «свободно» — так ждёт ui.dialogs.GameDialog
        g["conditions"] = cond.get(g["game_id"], Counter())
        mine = cats.get(g["game_id"], [])
        g["category_ids"] = [i for i, _ in mine]
        g["category_names"] = [n for _, n in mine]
        g["categories_text"] = ", ".join(g["category_names"]) or "—"
    return games


def save_game(db: Database, session, game_id: int | None, v: dict) -> None:
    """v: title, publisher, min_players, max_players, avg_duration_min, complexity, category_ids (список или None).
    Игра и её связи с категориями (GAME_CATEGORIES) пишутся одной транзакцией."""
    _require(session, "games_edit")
    title = (v["title"] or "").strip()
    if not title:
        raise StaffError("Введите название игры.")
    if len(title) > 150:
        raise StaffError("Название игры — не длиннее 150 символов.")
    publisher = (v["publisher"] or "").strip() or None
    if publisher and len(publisher) > 100:
        raise StaffError("Название издателя — не длиннее 100 символов.")
    if v["min_players"] < 1:
        raise StaffError("Минимум игроков — не меньше 1.")
    if v["max_players"] < v["min_players"]:
        raise StaffError("Максимум игроков не может быть меньше минимума.")
    if v["max_players"] > 255:
        raise StaffError("Максимум игроков — не больше 255.")
    if not 1 <= v["complexity"] <= 5:
        raise StaffError("Сложность — число от 1 до 5.")
    if v["avg_duration_min"] is not None and not 0 < v["avg_duration_min"] <= 32767:
        raise StaffError("Время партии должно быть положительным числом минут (или оставьте поле пустым).")
    cat_ids = sorted(set(v.get("category_ids") or []))
    known = {r["category_id"] for r in db.query("SELECT category_id FROM CATEGORIES")}
    if any(i not in known for i in cat_ids):
        raise StaffError("Одна из выбранных категорий уже удалена. Закройте форму и откройте её заново.")
    if game_id is not None and not _one(db, "SELECT game_id FROM GAMES WHERE game_id = ?", (game_id,)):
        raise StaffError("Игра не найдена (возможно, уже удалена).")
    for g in db.query("SELECT game_id, title FROM GAMES"):
        if g["title"].strip().lower() == title.lower() and g["game_id"] != game_id:
            raise StaffError(f"Игра «{g['title']}» уже есть в каталоге.")
    params = (title, publisher, v["min_players"], v["max_players"], v["avg_duration_min"], v["complexity"])
    if game_id is None:
        ops = [("INSERT INTO GAMES (title, publisher, min_players, max_players, avg_duration_min, complexity) "
                "VALUES (?, ?, ?, ?, ?, ?)", params)]
        # id новой игры в одной транзакции известен только базе — берём его подзапросом по (уникальному) названию
        ops += [("INSERT INTO GAME_CATEGORIES (game_id, category_id) "
                 "SELECT game_id, ? FROM GAMES WHERE title = ?", (cid, title)) for cid in cat_ids]
    else:
        ops = [("UPDATE GAMES SET title = ?, publisher = ?, min_players = ?, max_players = ?, "
                "avg_duration_min = ?, complexity = ? WHERE game_id = ?", params + (game_id,)),
               ("DELETE FROM GAME_CATEGORIES WHERE game_id = ?", (game_id,))]
        ops += [("INSERT INTO GAME_CATEGORIES (game_id, category_id) VALUES (?, ?)", (game_id, cid))
                for cid in cat_ids]
    db.run(ops)


def delete_game(db: Database, session, game_id: int) -> None:
    """Игру с копиями или турнирами удалить нельзя (понятное сообщение). Связи с категориями снимаются сами."""
    _require(session, "games_edit")
    g = _one(db, "SELECT title FROM GAMES WHERE game_id = ?", (game_id,))
    if not g:
        raise StaffError("Игра не найдена (возможно, уже удалена).")
    n = _count(db, "SELECT COUNT(*) AS n FROM COPIES WHERE game_id = ?", (game_id,))
    if n:
        raise StaffError(f"У игры «{g['title']}» есть копии ({n} шт.). Сначала удалите копии на странице «Копии на полках».")
    n = _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENTS WHERE game_id = ?", (game_id,))
    if n:
        raise StaffError(f"Игра «{g['title']}» указана в турнирах ({n} шт.). Сначала удалите или измените эти турниры.")
    db.run([("DELETE FROM GAME_CATEGORIES WHERE game_id = ?", (game_id,)),
            ("DELETE FROM GAMES WHERE game_id = ?", (game_id,))])


# ================================================================ категории игр
def list_categories(db: Database) -> list[dict]:
    rows = db.query("SELECT c.category_id, c.name, "
                    "(SELECT COUNT(*) FROM GAME_CATEGORIES gc WHERE gc.category_id = c.category_id) AS games "
                    "FROM CATEGORIES c ORDER BY c.name")
    for r in rows:
        r["games"] = int(r["games"])
    return rows


def save_category(db: Database, session, category_id: int | None, v: dict) -> None:
    """v: name."""
    _require(session, "categories_edit")
    name = (v["name"] or "").strip()
    if not name:
        raise StaffError("Введите название категории.")
    if len(name) > 60:
        raise StaffError("Название категории — не длиннее 60 символов.")
    if category_id is not None and not _one(db, "SELECT category_id FROM CATEGORIES WHERE category_id = ?",
                                            (category_id,)):
        raise StaffError("Категория не найдена (возможно, уже удалена).")
    for c in db.query("SELECT category_id, name FROM CATEGORIES"):
        if c["name"].strip().lower() == name.lower() and c["category_id"] != category_id:
            raise StaffError(f"Категория «{c['name']}» уже существует.")
    if category_id is None:
        db.run([("INSERT INTO CATEGORIES (name) VALUES (?)", (name,))])
    else:
        db.run([("UPDATE CATEGORIES SET name = ? WHERE category_id = ?", (name, category_id))])


def delete_category(db: Database, session, category_id: int, with_links: bool = False) -> int:
    """Если категория назначена играм — без with_links=True отказ с числом игр; с ним связи
    GAME_CATEGORIES снимаются в той же транзакции. Возвращает число снятых связей."""
    _require(session, "categories_edit")
    c = _one(db, "SELECT name FROM CATEGORIES WHERE category_id = ?", (category_id,))
    if not c:
        raise StaffError("Категория не найдена (возможно, уже удалена).")
    n = _count(db, "SELECT COUNT(*) AS n FROM GAME_CATEGORIES WHERE category_id = ?", (category_id,))
    ops = []
    if n:
        if not with_links:
            raise StaffError(f"Категория «{c['name']}» назначена {n} "
                             f"{services.plural(n, ('игре', 'играм', 'играм'))}. Сначала снимите её у этих игр.")
        ops.append(("DELETE FROM GAME_CATEGORIES WHERE category_id = ?", (category_id,)))
    ops.append(("DELETE FROM CATEGORIES WHERE category_id = ?", (category_id,)))
    db.run(ops)
    return n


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


# ---- права и подтверждение стажёра
def _account_role(db: Database, staff_id: int) -> str | None:
    r = _one(db, "SELECT role FROM ACCOUNTS WHERE staff_id = ?", (staff_id,))
    return r["role"] if r else None


def confirm_by_staff(db: Database, session, login: str, password: str) -> int:
    """Подтверждение операции стажёра: логин и пароль ДРУГОГО сотрудника, который вправе подтверждать
    (permissions: rent_confirm — директор и менеджеры). Возвращает staff_id подтвердившего."""
    sid = services.verify_staff_credentials(db, login, password, session.staff_id)
    if sid is None:
        raise StaffError("Неверный логин или пароль, либо это ваша собственная учётная запись.")
    _check_confirmer(db, session, sid)
    return sid


def _check_confirmer(db: Database, session, confirmer_id: int) -> None:
    if confirmer_id == session.staff_id:
        raise StaffError("Подтверждать должен другой сотрудник, не вы сами.")
    if not permissions.can(_account_role(db, confirmer_id), "rent_confirm"):
        raise StaffError("Подтвердить может только директор или менеджер.")


def _authorize_rent(db: Database, session, op: str, confirmed_by: int | None) -> None:
    """op: create | return | edit (см. permissions.rent_mode). Стажёру без подтверждения — отказ."""
    mode = permissions.rent_mode(session, op)
    if mode is None:
        raise StaffError("У вашей роли нет права на это действие.")
    if mode == "confirm":
        if confirmed_by is None:
            raise StaffError("Нужно подтверждение директора или менеджера (его логин и пароль).")
        _check_confirmer(db, session, confirmed_by)


# ---- штраф
def fine_rate(db: Database, member_id: int) -> tuple[float, str]:
    """Ставка штрафа, ₽/день, по ТЕКУЩЕМУ тарифу участника (MEMBERSHIP_PLANS.fine_per_day).
    Если тарифа нет (подписка истекла и plan_id обнулён) — ставка из config.FINE_PER_DAY.
    Возвращает (ставка, источник): 'plan' | 'config'."""
    r = _one(db, "SELECT p.fine_per_day FROM MEMBERS m JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id "
                 "WHERE m.member_id = ?", (member_id,))
    if r and r["fine_per_day"] is not None:
        return _f(r["fine_per_day"]), "plan"
    return float(config.FINE_PER_DAY), "config"


def calc_fine(db: Database, member_id: int, due_date: dt.date, return_date: dt.date | None) -> float:
    """Дни просрочки × ставка; 0, если вернули в срок или игра ещё на руках."""
    if return_date is None or return_date <= due_date:
        return 0.0
    return (return_date - due_date).days * fine_rate(db, member_id)[0]


# ---- выдача
def check_issue(db: Database, member_id: int, copy_id: int, due_date: dt.date,
                today: dt.date | None = None) -> dict:
    """Все правила выдачи, ничего не записывает (форма вызывает её ДО запроса подтверждения у стажёра).
    Правила: у участника есть тариф и активная подписка; лимит активных аренд тарифа не исчерпан;
    копия на полке и не damaged; срок — не в прошлом, не дольше max_days_for_rent дней и не позже конца подписки."""
    today = today or dt.date.today()
    m = get_member(db, member_id, today)
    sub = m["sub"]
    if m["plan_id"] is None:
        raise StaffError(f"У участника «{m['full_name']}» нет тарифа — игру выдать нельзя.")
    if not sub["active"]:
        raise StaffError(f"У участника «{m['full_name']}» подписка истекла — игру выдать нельзя.")
    if m["free_slots"] <= 0:
        raise StaffError(f"Лимит тарифа «{sub['plan_name']}» исчерпан: на руках {m['on_hands']} "
                         f"из {sub['max_rentals']}.")
    copy = _one(db, "SELECT copy_id, is_on_shelf, condition_status FROM COPIES WHERE copy_id = ?", (copy_id,))
    if not copy:
        raise StaffError("Копия не найдена.")
    if not bool(copy["is_on_shelf"]):
        raise StaffError("Эта копия сейчас не на полке (уже выдана).")
    if copy["condition_status"] == "damaged":
        raise StaffError("Копия повреждена — выдавать её нельзя.")
    if due_date < today:
        raise StaffError("Срок возврата не может быть в прошлом.")
    if m["max_days"] is not None and (due_date - today).days > m["max_days"]:
        raise StaffError(f"Тариф «{sub['plan_name']}» позволяет держать игру не больше {m['max_days']} дн. "
                         f"— вернуть нужно не позже {today + dt.timedelta(days=m['max_days']):%d.%m.%Y}.")
    if due_date > sub["end_date"]:
        raise StaffError(f"Срок возврата не может быть позже окончания подписки ({sub['end_date']:%d.%m.%Y}).")
    return {"member": m, "copy": copy}


def default_due_date(member: dict, today: dt.date | None = None) -> dt.date | None:
    """Срок по умолчанию для формы выдачи: сегодня + max_days_for_rent, но не позже конца подписки."""
    today = today or dt.date.today()
    end = member["sub"]["end_date"]
    if end is None:
        return None
    return min(end, today + dt.timedelta(days=member["max_days"])) if member["max_days"] else end


def issue_rental(db: Database, session, member_id: int, copy_id: int, due_date: dt.date,
                 today: dt.date | None = None, confirmed_by: int | None = None) -> None:
    """Выдача игры одной транзакцией: INSERT в RENTALS + is_on_shelf = 0. В RENTALS.staff_id пишется тот,
    кто вошёл в систему (для стажёра — он сам; confirmed_by в БД не сохраняется — столбца для него нет)."""
    today = today or dt.date.today()
    _authorize_rent(db, session, "create", confirmed_by)
    if not session.staff_id:
        raise StaffError("Не удалось определить сотрудника для записи об аренде.")
    check_issue(db, member_id, copy_id, due_date, today)
    db.run([("INSERT INTO RENTALS (copy_id, member_id, staff_id, rental_date, due_date, fine_amount) "
             "VALUES (?, ?, ?, ?, ?, 0)", (copy_id, member_id, session.staff_id, today, due_date)),
            ("UPDATE COPIES SET is_on_shelf = 0 WHERE copy_id = ?", (copy_id,))])


# ---- возврат
def _get_rental(db: Database, rental_id: int) -> dict:
    r = _one(db, "SELECT rental_id, copy_id, member_id, rental_date, due_date, return_date, fine_amount "
                 "FROM RENTALS WHERE rental_id = ?", (rental_id,))
    if not r:
        raise StaffError("Запись об аренде не найдена (возможно, уже удалена).")
    return r


def check_return(db: Database, rental_id: int, return_date: dt.date, today: dt.date | None = None) -> dict:
    """Проверка возврата без записи. Возвращает {'rental', 'overdue_days', 'rate', 'rate_source', 'fine'}."""
    today = today or dt.date.today()
    r = _get_rental(db, rental_id)
    if r["return_date"] is not None:
        raise StaffError("Эта игра уже возвращена.")
    if return_date < r["rental_date"]:
        raise StaffError("Дата возврата раньше даты выдачи.")
    if return_date > today:
        raise StaffError("Дата возврата не может быть в будущем.")
    rate, source = fine_rate(db, r["member_id"])
    late = max(0, (return_date - r["due_date"]).days)
    return {"rental": r, "overdue_days": late, "rate": rate, "rate_source": source, "fine": late * rate}


def return_rental(db: Database, session, rental_id: int, return_date: dt.date,
                  today: dt.date | None = None, confirmed_by: int | None = None) -> float:
    """Возврат одной транзакцией: return_date, fine_amount (дни просрочки × fine_per_day тарифа участника,
    иначе 0), is_on_shelf = 1. Штраф считается автоматически. Возвращает начисленный штраф."""
    _authorize_rent(db, session, "return", confirmed_by)
    info = check_return(db, rental_id, return_date, today)
    db.run([("UPDATE RENTALS SET return_date = ?, fine_amount = ? WHERE rental_id = ?",
             (return_date, info["fine"], rental_id)),
            ("UPDATE COPIES SET is_on_shelf = 1 WHERE copy_id = ?", (info["rental"]["copy_id"],))])
    return info["fine"]


# ---- правка и удаление (директор и все менеджеры — любые записи; стажёр — с подтверждением)
def _prepare_update(db: Database, rental_id: int, due_date: dt.date, return_date: dt.date | None,
                    today: dt.date) -> tuple[list, float]:
    r = _get_rental(db, rental_id)
    if due_date < r["rental_date"]:
        raise StaffError("Срок возврата раньше даты выдачи.")
    if return_date is not None:
        if return_date < r["rental_date"]:
            raise StaffError("Дата возврата раньше даты выдачи.")
        if return_date > today:
            raise StaffError("Дата возврата не может быть в будущем.")
    # штраф пересчитывается только если изменились даты — иначе остаётся сохранённый
    # (чтобы правка старой записи не переписала штраф по нынешней ставке тарифа)
    if due_date != r["due_date"] or return_date != r["return_date"]:
        fine = calc_fine(db, r["member_id"], due_date, return_date)
    else:
        fine = _f(r["fine_amount"])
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
    return ops, fine


def check_update_rental(db: Database, rental_id: int, due_date: dt.date, return_date: dt.date | None,
                        today: dt.date | None = None) -> float:
    """Проверка правки без записи. Возвращает штраф, который будет записан."""
    return _prepare_update(db, rental_id, due_date, return_date, today or dt.date.today())[1]


def update_rental(db: Database, session, rental_id: int, due_date: dt.date, return_date: dt.date | None,
                  today: dt.date | None = None, confirmed_by: int | None = None) -> float:
    """Правка срока и даты возврата. Штраф пересчитывается автоматически. Возвращает штраф записи."""
    _authorize_rent(db, session, "edit", confirmed_by)
    ops, fine = _prepare_update(db, rental_id, due_date, return_date, today or dt.date.today())
    db.run(ops)
    return fine


def delete_rental(db: Database, session, rental_id: int, confirmed_by: int | None = None) -> None:
    _authorize_rent(db, session, "edit", confirmed_by)
    r = _get_rental(db, rental_id)
    ops = [("DELETE FROM RENTALS WHERE rental_id = ?", (rental_id,))]
    if r["return_date"] is None:                                 # игра была на руках — возвращаем копию на полку
        ops.append(("UPDATE COPIES SET is_on_shelf = 1 WHERE copy_id = ?", (r["copy_id"],)))
    db.run(ops)


# ================================================================ турниры
_MAX_LOCATION = 150          # TOURNAMENTS.location — NVARCHAR(150)
_MAX_SEATS = 32767           # TOURNAMENTS.max_participants — SMALLINT


def _get_tournament(db: Database, tournament_id: int) -> dict:
    t = _one(db, "SELECT t.tournament_id, t.event_date, t.max_participants, g.title AS game_title "
                 "FROM TOURNAMENTS t JOIN GAMES g ON g.game_id = t.game_id WHERE t.tournament_id = ?",
             (tournament_id,))
    if not t:
        raise StaffError("Турнир не найден (возможно, уже удалён).")
    return t


def _participants_count(db: Database, tournament_id: int) -> int:
    return _count(db, "SELECT COUNT(*) AS n FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,))


def list_tournaments(db: Database, today: dt.date | None = None) -> list[dict]:
    """Турниры с заполненностью: participants (записано), max_participants (мест всего), seats_left, is_full."""
    today = today or dt.date.today()
    rows = db.query(
        "SELECT t.tournament_id, t.game_id, g.title AS game_title, t.event_date, t.location, t.max_participants, "
        "(SELECT COUNT(*) FROM TOURNAMENT_PARTICIPANTS x WHERE x.tournament_id = t.tournament_id) AS participants "
        "FROM TOURNAMENTS t JOIN GAMES g ON g.game_id = t.game_id ORDER BY t.event_date DESC, t.tournament_id DESC")
    for r in rows:
        r["participants"] = int(r["participants"])
        r["max_participants"] = int(r["max_participants"])
        r["seats_left"] = max(0, r["max_participants"] - r["participants"])
        r["is_full"] = r["participants"] >= r["max_participants"]
        r["location"] = r["location"] or ""
        r["status"] = "Предстоит" if r["event_date"] > today else "Прошёл"
    return rows


def save_tournament(db: Database, session, tournament_id: int | None, v: dict) -> None:
    """v: game_id, event_date, location, max_participants. Право — tournaments_edit."""
    _require(session, "tournaments_edit")
    if not v.get("event_date"):
        raise StaffError("Укажите дату турнира.")
    location = (v.get("location") or "").strip() or None
    if location and len(location) > _MAX_LOCATION:
        raise StaffError(f"Расположение — не длиннее {_MAX_LOCATION} символов.")
    seats = v["max_participants"]
    if seats < 1:
        raise StaffError("Максимум участников — не меньше 1.")
    if seats > _MAX_SEATS:
        raise StaffError(f"Максимум участников — не больше {_MAX_SEATS}.")
    if not _one(db, "SELECT game_id FROM GAMES WHERE game_id = ?", (v["game_id"],)):
        raise StaffError("Игра не найдена (возможно, уже удалена).")
    params = (v["game_id"], v["event_date"], location, seats)
    if tournament_id is None:
        db.run([("INSERT INTO TOURNAMENTS (game_id, event_date, location, max_participants) "
                 "VALUES (?, ?, ?, ?)", params)])
        return
    _get_tournament(db, tournament_id)
    n = _participants_count(db, tournament_id)
    if seats < n:
        raise StaffError(f"В турнире уже {n} участников — максимум не может быть меньше.")
    db.run([("UPDATE TOURNAMENTS SET game_id = ?, event_date = ?, location = ?, max_participants = ? "
             "WHERE tournament_id = ?", params + (tournament_id,))])


def delete_tournament(db: Database, session, tournament_id: int) -> None:
    """Удаляет турнир вместе с записанными участниками и местами (одна транзакция). Право — tournaments_edit."""
    _require(session, "tournaments_edit")
    _get_tournament(db, tournament_id)
    db.run([("DELETE FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?", (tournament_id,)),
            ("DELETE FROM TOURNAMENTS WHERE tournament_id = ?", (tournament_id,))])


def list_participants(db: Database, tournament_id: int) -> list[dict]:
    return db.query(
        "SELECT tp.member_id, m.full_name, m.phone, m.email, tp.place "
        "FROM TOURNAMENT_PARTICIPANTS tp JOIN MEMBERS m ON m.member_id = tp.member_id "
        "WHERE tp.tournament_id = ? "
        "ORDER BY CASE WHEN tp.place IS NULL THEN 1 ELSE 0 END, tp.place, m.full_name", (tournament_id,))


def _participant(db: Database, tournament_id: int, member_id: int) -> dict | None:
    return _one(db, "SELECT member_id, place FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND member_id = ?",
                (tournament_id, member_id))


def add_participant(db: Database, session, tournament_id: int, member_id: int) -> None:
    """Записать участника: не больше max_participants, один участник — один раз. Право — participants_edit.
    Сама вставка тоже условная (мест хватает и участника ещё нет): если между проверкой и записью кто-то
    успел занять место, лишняя строка не появится, а пользователь получит понятное сообщение."""
    _require(session, "participants_edit")
    t = _get_tournament(db, tournament_id)
    if not _one(db, "SELECT member_id FROM MEMBERS WHERE member_id = ?", (member_id,)):
        raise StaffError("Участник не найден (возможно, уже удалён).")
    if _participant(db, tournament_id, member_id):
        raise StaffError("Этот участник уже записан на турнир.")
    n = _participants_count(db, tournament_id)
    if n >= int(t["max_participants"]):
        raise StaffError(f"Мест больше нет: записано {n} из {t['max_participants']}.")
    db.run([("INSERT INTO TOURNAMENT_PARTICIPANTS (tournament_id, member_id, place) "
             "SELECT ?, ?, NULL "
             "WHERE NOT EXISTS (SELECT 1 FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND member_id = ?) "
             "AND (SELECT COUNT(*) FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ?) "
             "< (SELECT max_participants FROM TOURNAMENTS WHERE tournament_id = ?)",
             (tournament_id, member_id, tournament_id, member_id, tournament_id, tournament_id))])
    if not _participant(db, tournament_id, member_id):
        raise StaffError("Не удалось записать участника: данные турнира только что изменились "
                         "(места закончились или участник уже записан). Обновите список.")


def remove_participant(db: Database, session, tournament_id: int, member_id: int) -> None:
    """Убрать участника из турнира (его место освобождается). Право — participants_edit."""
    _require(session, "participants_edit")
    _get_tournament(db, tournament_id)
    if not _participant(db, tournament_id, member_id):
        raise StaffError("Этот участник не записан на турнир (возможно, уже убран).")
    db.run([("DELETE FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND member_id = ?",
             (tournament_id, member_id))])


def set_place(db: Database, session, tournament_id: int, member_id: int, place: int | None) -> None:
    """Назначить место (None — снять). Место — от 1 до числа записанных, в турнире не повторяется.
    Право — participants_edit. Как и при записи, UPDATE условный: занять место, которое только что
    взяли, не получится."""
    _require(session, "participants_edit")
    _get_tournament(db, tournament_id)
    if not _participant(db, tournament_id, member_id):
        raise StaffError("Этот участник не записан на турнир (возможно, уже убран).")
    if place is None:
        db.run([("UPDATE TOURNAMENT_PARTICIPANTS SET place = NULL WHERE tournament_id = ? AND member_id = ?",
                 (tournament_id, member_id))])
        return
    n = _participants_count(db, tournament_id)
    if not 1 <= place <= n:
        raise StaffError(f"Место должно быть от 1 до {n} (по числу участников).")
    other = _one(db, "SELECT m.full_name FROM TOURNAMENT_PARTICIPANTS tp JOIN MEMBERS m ON m.member_id = tp.member_id "
                     "WHERE tp.tournament_id = ? AND tp.place = ? AND tp.member_id <> ?",
                 (tournament_id, place, member_id))
    if other:
        raise StaffError(f"Место {place} уже занято: {other['full_name']}. Сначала измените его.")
    db.run([("UPDATE TOURNAMENT_PARTICIPANTS SET place = ? WHERE tournament_id = ? AND member_id = ? "
             "AND NOT EXISTS (SELECT 1 FROM TOURNAMENT_PARTICIPANTS WHERE tournament_id = ? AND place = ? "
             "AND member_id <> ?)",
             (place, tournament_id, member_id, tournament_id, place, member_id))])
    now = _participant(db, tournament_id, member_id)
    if not now or now["place"] != place:
        raise StaffError(f"Не удалось назначить место {place}: оно только что занято. Обновите список.")


# ================================================================ тарифные планы
# Границы типов столбцов MEMBERSHIP_PLANS (create_boardgameclub_db_v3_2.sql). Выход за них СУБД отвергнет
# малопонятной ошибкой «arithmetic overflow», поэтому проверяем заранее.
_MAX_PLAN_NAME = 60                 # name — NVARCHAR(60)
_MAX_PLAN_RENTALS = 255             # max_active_rentals — TINYINT
_MAX_PLAN_DAYS = 32767              # duration_days, max_days_for_rent — SMALLINT
_MAX_PLAN_MONEY = 99_999_999.99     # price, fine_per_day — DECIMAL(10,2)
_PLAN_NOUN = ("участника", "участников", "участников")      # «у 1 участника / у 5 участников»


def list_plans(db: Database) -> list[dict]:
    rows = db.query("SELECT p.plan_id, p.name, p.price, p.max_active_rentals, p.duration_days, "
                    "p.max_days_for_rent, p.fine_per_day, "
                    "(SELECT COUNT(*) FROM MEMBERS m WHERE m.plan_id = p.plan_id) AS members "
                    "FROM MEMBERSHIP_PLANS p ORDER BY p.price, p.plan_id")
    for r in rows:
        r["price"], r["fine_per_day"] = _f(r["price"]), _f(r["fine_per_day"])
        r["members"] = int(r["members"])
        r["max_days_for_rent"] = int(r["max_days_for_rent"])
    return rows


def _plan_int(x, title: str, maximum: int) -> int:
    if x is None:
        raise StaffError(f"Заполните поле «{title}».")
    if isinstance(x, bool) or not isinstance(x, int):
        raise StaffError(f"Поле «{title}»: нужно целое число.")
    if not 1 <= x <= maximum:
        raise StaffError(f"Поле «{title}»: от 1 до {maximum}.")
    return x


def _plan_money(x, title: str) -> float:
    """Денежное поле DECIMAL(10,2): число >= 0, не больше 99 999 999,99, не больше двух знаков после запятой."""
    if x is None:
        raise StaffError(f"Заполните поле «{title}».")
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise StaffError(f"Поле «{title}»: нужно число.")
    if x < 0:
        raise StaffError(f"Поле «{title}»: не может быть отрицательным.")
    if x > _MAX_PLAN_MONEY:
        biggest = f"{_MAX_PLAN_MONEY:,.2f}".replace(",", " ").replace(".", ",")          # 99 999 999,99
        raise StaffError(f"Поле «{title}»: не больше {biggest}.")
    d = Decimal(str(x))
    if d.as_tuple().exponent < -2:
        raise StaffError(f"Поле «{title}»: не больше двух знаков после запятой.")
    return float(d)


def _plan_values(v: dict) -> dict:
    """Проверка полей тарифа по CHECK из схемы: price >= 0; max_active_rentals > 0; duration_days > 0;
    0 < max_days_for_rent <= duration_days; fine_per_day >= 0 (+ границы типов и длина названия)."""
    name = (v.get("name") or "").strip()
    if not name:
        raise StaffError("Введите название тарифа.")
    if len(name) > _MAX_PLAN_NAME:
        raise StaffError(f"Название тарифа — не длиннее {_MAX_PLAN_NAME} символов.")
    out = {"name": name,
           "price": _plan_money(v.get("price"), "Цена, ₽"),
           "max_active_rentals": _plan_int(v.get("max_active_rentals"), "Максимум игр на руках", _MAX_PLAN_RENTALS),
           "duration_days": _plan_int(v.get("duration_days"), "Длительность подписки, дней", _MAX_PLAN_DAYS),
           "max_days_for_rent": _plan_int(v.get("max_days_for_rent"), "Максимальный срок аренды, дней", _MAX_PLAN_DAYS),
           "fine_per_day": _plan_money(v.get("fine_per_day"), "Штраф за день просрочки, ₽")}
    if out["max_days_for_rent"] > out["duration_days"]:
        raise StaffError(f"Максимальный срок аренды ({out['max_days_for_rent']} дн.) не может быть больше "
                         f"длительности подписки ({out['duration_days']} дн.).")
    return out


def _get_plan(db: Database, plan_id: int) -> dict:
    p = _one(db, "SELECT plan_id, name, max_active_rentals, duration_days FROM MEMBERSHIP_PLANS WHERE plan_id = ?",
             (plan_id,))
    if not p:
        raise StaffError("Тариф не найден (возможно, уже удалён).")
    return p


def plan_impact(db: Database, plan_id: int, v: dict, today: dt.date | None = None) -> dict:
    """Что изменится у участников этого тарифа, если сохранить значения v (ничего не записывает).
    members — сколько их у тарифа; expiring — у скольких активная подписка закончится сразу (новая
    длительность короче уже прожитого срока); over_limit — у скольких на руках больше игр, чем
    разрешит новый лимит (игры останутся, но новые не выдадут)."""
    today = today or dt.date.today()
    new = _plan_values(v)
    old = _get_plan(db, plan_id)
    old_days, new_days = int(old["duration_days"]), new["duration_days"]
    members = db.query("SELECT member_id, reg_date FROM MEMBERS WHERE plan_id = ?", (plan_id,))
    expiring = sum(1 for m in members
                   if old_days - (today - m["reg_date"]).days > 0 >= new_days - (today - m["reg_date"]).days)
    held = db.query("SELECT r.member_id, COUNT(*) AS n FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id "
                    "WHERE m.plan_id = ? AND r.return_date IS NULL GROUP BY r.member_id", (plan_id,))
    over_limit = sum(1 for r in held if int(r["n"]) > new["max_active_rentals"])
    return {"members": len(members), "expiring": expiring, "over_limit": over_limit}


def save_plan(db: Database, session, plan_id: int | None, v: dict, allow_expire: bool = False,
              today: dt.date | None = None) -> None:
    """v: name, price, max_active_rentals, duration_days, max_days_for_rent, fine_per_day. Право — plans_edit.
    Если новая длительность сразу завершает подписки участников, без allow_expire=True — отказ
    (форма сначала показывает plan_impact и спрашивает подтверждение)."""
    _require(session, "plans_edit")
    new = _plan_values(v)
    for p in db.query("SELECT plan_id, name FROM MEMBERSHIP_PLANS"):
        if p["name"].strip().lower() == new["name"].lower() and p["plan_id"] != plan_id:
            raise StaffError(f"Тариф «{p['name']}» уже существует.")
    params = (new["name"], new["price"], new["max_active_rentals"], new["duration_days"],
              new["max_days_for_rent"], new["fine_per_day"])
    if plan_id is None:
        db.run([("INSERT INTO MEMBERSHIP_PLANS (name, price, max_active_rentals, duration_days, "
                 "max_days_for_rent, fine_per_day) VALUES (?, ?, ?, ?, ?, ?)", params)])
        return
    imp = plan_impact(db, plan_id, v, today)                   # заодно проверяет, что тариф ещё существует
    if imp["expiring"] and not allow_expire:
        raise StaffError(f"Новая длительность ({new['duration_days']} дн.) сразу завершит подписку у "
                         f"{imp['expiring']} {services.plural(imp['expiring'], _PLAN_NOUN)}. Подтвердите изменение.")
    db.run([("UPDATE MEMBERSHIP_PLANS SET name = ?, price = ?, max_active_rentals = ?, duration_days = ?, "
             "max_days_for_rent = ?, fine_per_day = ? WHERE plan_id = ?", params + (plan_id,))])


def delete_plan(db: Database, session, plan_id: int) -> None:
    """Удаляет тариф, на который не ссылается ни один участник (MEMBERS.plan_id). Право — plans_edit.
    Само удаление условное (NOT EXISTS): если участник успел получить тариф между проверкой и удалением,
    строка не удалится, а пользователь увидит понятное сообщение, а не ошибку внешнего ключа."""
    _require(session, "plans_edit")
    plan = _get_plan(db, plan_id)
    users = db.query("SELECT full_name FROM MEMBERS WHERE plan_id = ? ORDER BY member_id", (plan_id,))
    if users:
        n = len(users)
        names = ", ".join(u["full_name"] for u in users[:3]) + (" и др." if n > 3 else "")
        raise StaffError(f"Тариф «{plan['name']}» сейчас у {n} {services.plural(n, _PLAN_NOUN)} ({names}) — "
                         "удалить его нельзя: удалять можно только тариф, которого нет ни у одного участника.")
    db.run([("DELETE FROM MEMBERSHIP_PLANS WHERE plan_id = ? "
             "AND NOT EXISTS (SELECT 1 FROM MEMBERS WHERE plan_id = ?)", (plan_id, plan_id))])
    if _one(db, "SELECT plan_id FROM MEMBERSHIP_PLANS WHERE plan_id = ?", (plan_id,)):
        raise StaffError(f"Тариф «{plan['name']}» не удалён: у него только что появились участники. Обновите список.")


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
