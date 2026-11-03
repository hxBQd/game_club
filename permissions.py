"""Матрица прав «роль → разрешённые действия» (по ШАПКЕ курсовой) и функция can(user, action).

Единственное место, где описано, кто что может. Формы и сервисы спрашивают can(...),
а не сравнивают роль со строкой.

Правило: не названное в ШАПКЕ — не разрешено.
РЕШЕНИЕ ПО АРЕНДАМ (A4, заменяет «свои записи и записи стажёров»): директор и любой менеджер
(manager, manager_games, manager_tournaments) правят и удаляют ВСЕ записи аренды — чтобы на смене можно
было закрыть выдачу коллеги. Стажёр только смотрит; любая его запись в БД (выдача, возврат, правка,
удаление) требует подтверждения логином и паролем директора/менеджера (действие rent_confirm).
РЕШЕНИЕ ПО ТУРНИРАМ (A6): просмотр турниров и их участников/мест есть у ВСЕХ сотрудников (manager и manager_games —
«остальные только просмотр»); добавлять, изменять, удалять турниры, записывать участников и назначать места могут
только manager_tournaments и director (действия tournaments_edit, participants_edit).
Неизвестное имя действия — ошибка (ValueError),
а не тихое «нет», чтобы опечатка в форме не превращалась в «кнопка пропала».
"""
from __future__ import annotations

# ----------------------------------------------------------------- действия
ACTIONS: dict[str, str] = {
    # просмотр (view_all — зонтик: даёт все view_*)
    "view_all":        "просмотр всей информации БД",
    "view_dashboard":  "страница «Обзор»",
    "view_members":    "участники и их подписки",
    "view_games":      "игры",
    "view_categories": "категории игр",
    "view_copies":     "экземпляры игр, включая размещение (шкаф/полка/ряд)",
    "view_rentals":    "записи аренды",
    "view_tournaments": "турниры и их участники",
    "view_plans":      "тарифные планы",
    "view_staff":      "список сотрудников",
    # аренды
    "rent_create":     "выдать экземпляр (оформить аренду)",
    "rent_return":     "принять экземпляр (возврат)",
    "rent_create_confirmed": "выдать экземпляр — только с подтверждением логином/паролем другого сотрудника",
    "rent_return_confirmed": "принять экземпляр — только с подтверждением другого сотрудника",
    "rent_edit":       "изменять/удалять ЛЮБЫЕ записи аренды (директор и все менеджеры взаимозаменяемы на смене)",
    "rent_edit_confirmed": "изменять/удалять записи аренды — только с подтверждением директора или менеджера",
    "rent_confirm":    "подтверждать логином/паролем операции стажёра (быть «подтверждающим»)",
    # каталог
    "games_edit":      "добавлять/изменять/удалять игры",
    "categories_edit": "добавлять/изменять/удалять категории игр",
    "copies_edit":     "добавлять/изменять/удалять экземпляры",
    "shelves_edit":    "менять размещение экземпляров (шкаф/полка/ряд)",
    # турниры
    "tournaments_edit": "добавлять/изменять/удалять турниры",
    "participants_edit": "записывать участников турнира и назначать места",
    # тарифы
    "plans_edit":      "добавлять/изменять/удалять тарифы (включая fine_per_day)",
}

# ----------------------------------------------------------------- роли
ROLE_TITLES = {"director": "Директор", "manager": "Менеджер", "manager_games": "Менеджер по играм",
               "manager_tournaments": "Менеджер по турнирам", "intern": "Стажёр"}

_MANAGER = frozenset({
    "view_dashboard", "view_members", "view_games", "view_categories", "view_copies", "view_rentals",
    "view_tournaments",
    "rent_create", "rent_return", "rent_edit", "rent_confirm",
})
_GAMES = frozenset({"games_edit", "categories_edit", "copies_edit", "shelves_edit"})
_TOURNAMENTS = frozenset({"tournaments_edit", "participants_edit"})      # просмотр турниров уже в _MANAGER

# manager_games / manager_tournaments / director наследуют manager (объединением множеств).
ROLE_ACTIONS: dict[str, frozenset[str]] = {
    "manager": _MANAGER,
    "manager_games": _MANAGER | _GAMES,
    "manager_tournaments": _MANAGER | _TOURNAMENTS,
    "director": _MANAGER | _GAMES | _TOURNAMENTS | {"view_all", "view_plans", "view_staff", "plans_edit"},
    "intern": frozenset({"view_all", "rent_create_confirmed", "rent_return_confirmed", "rent_edit_confirmed"}),
}

for _role, _acts in ROLE_ACTIONS.items():           # защита от опечаток в самой матрице
    _bad = set(_acts) - set(ACTIONS)
    if _bad:
        raise RuntimeError(f"permissions: у роли {_role} неизвестные действия {sorted(_bad)}")


# ----------------------------------------------------------------- функции
def is_known_role(role: str | None) -> bool:
    return role in ROLE_ACTIONS


def role_of(user) -> str | None:
    """Роль сотрудника: из Session (services.Session) или строка. Участник и None → None."""
    if isinstance(user, str):
        return user
    if getattr(user, "role", None) != "staff":
        return None
    return getattr(user, "staff_role", None) or None


def actions_of(user) -> frozenset[str]:
    return ROLE_ACTIONS.get(role_of(user), frozenset())


def can(user, action: str) -> bool:
    """Разрешено ли действие пользователю (Session или имя роли). Участник клуба — всегда False."""
    if action not in ACTIONS:
        raise ValueError(f"Неизвестное действие: {action!r}")
    granted = actions_of(user)
    if action in granted:
        return True
    return action.startswith("view_") and "view_all" in granted


_RENT_OPS = {"create": ("rent_create", "rent_create_confirmed"),
             "return": ("rent_return", "rent_return_confirmed"),
             "edit":   ("rent_edit", "rent_edit_confirmed")}      # edit = изменить И удалить запись аренды


def rent_mode(user, op: str = "create") -> str | None:
    """Как пользователь может выполнить операцию с арендой: 'direct' — сам, 'confirm' — только с
    подтверждением директора/менеджера (стажёр), None — нельзя.
    op: 'create' (выдача), 'return' (приём), 'edit' (изменить или удалить запись)."""
    direct, confirm = _RENT_OPS[op]
    return "direct" if can(user, direct) else "confirm" if can(user, confirm) else None
