"""Описания столбцов таблиц персонала (используются и страницами, и окнами выбора)."""
from __future__ import annotations

from ui.widgets import Col, stars


def num_col(key, title, width=70, anchor="center", fmt=None) -> Col:
    fmt = fmt or (lambda v: str(v))
    return Col(key, title, width, anchor,
               display=lambda r: "—" if r[key] is None else fmt(r[key]),
               tokens=lambda r: {"—" if r[key] is None else fmt(r[key])},
               sort=lambda r: r[key])


def date_col(key, title, width=100) -> Col:
    return Col(key, title, width, "center",
               display=lambda r: f"{r[key]:%d.%m.%Y}" if r[key] else "—",
               tokens=lambda r: {r[key].isoformat() if r[key] else "—"},
               label=lambda t: t if t == "—" else f"{t[8:10]}.{t[5:7]}.{t[:4]}",
               sort=lambda r: r[key])


def fill_col(key="participants", max_key="max_participants", title="Записано / мест", width=130) -> Col:
    """Заполненность турнира «записано / мест всего»; сортировка — по доле заполнения, фильтр — по тексту."""
    def text(r):
        return f"{r[key]} / {r[max_key]}"
    return Col(key, title, width, "center", display=text, tokens=lambda r: {text(r)},
               sort=lambda r: (r[key] / r[max_key] if r[max_key] else 0, r[max_key]))


def stars_col(key="complexity", title="Сложность", width=100) -> Col:
    return Col(key, title, width, "center", display=lambda r: stars(r[key]),
               tokens=lambda r: {str(r[key])}, label=lambda t: f"{t} из 5  {stars(int(t))}")


def member_cols() -> list[Col]:
    """Поиск участника: member_id, тариф, ФИО, телефон, e-mail, дата регистрации (+ сколько уже взято)."""
    return [
        num_col("member_id", "ID", 56),
        Col("plan_label", "Тариф", 90, "center"),
        Col("full_name", "ФИО", 200, stretch=True),
        Col("phone", "Телефон", 120, display=lambda r: r["phone"] or "—"),
        Col("email", "Email", 150, stretch=True, display=lambda r: r["email"] or "—"),
        date_col("reg_date", "Дата регистрации", 140),
        Col("on_hands", "Взято", 84, "center", sort=lambda r: r["on_hands"],
            display=lambda r: f"{r['on_hands']} / {r['sub']['max_rentals']}",
            tokens=lambda r: {f"{r['on_hands']} / {r['sub']['max_rentals']}"}),
    ]


def copy_pick_cols() -> list[Col]:
    """Поиск копии: copy_id, название игры, шкаф, полка, ряд (+ состояние)."""
    return [
        num_col("copy_id", "ID копии", 90),
        Col("title", "Игра", 220, stretch=True),
        Col("bookcase", "Шкаф", 76, "center"),
        num_col("shelf_number", "Полка", 76),
        num_col("row_no", "Ряд", 70),
        Col("cond_text", "Состояние", 120, "center"),
    ]


def game_pick_cols() -> list[Col]:
    return [
        num_col("game_id", "ID", 56),
        Col("title", "Название", 240, stretch=True),
        Col("publisher", "Издатель", 170, stretch=True),
        num_col("min_players", "Игроков от", 100),
        num_col("max_players", "до", 56),
        stars_col(),
    ]
