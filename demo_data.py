"""Демо-база (SQLite) с той же схемой и похожими данными — чтобы посмотреть интерфейс без SQL Server.
Логины member_1 … member_16, пароль у всех: demo
  member_1 — Standard, активна · member_2 — Premium, 3 игры · member_3 — истекла (станет expired)
  member_4 — Trial, осталось 4 дня · member_6 — без подписки · member_7 — Family, осталось 5 дней
"""
import datetime as dt
import os
import random
import sqlite3

import security

DDL = """
CREATE TABLE GAMES (game_id INTEGER PRIMARY KEY, title TEXT NOT NULL, publisher TEXT, min_players INT NOT NULL,
  max_players INT NOT NULL, avg_duration_min INT, complexity INT NOT NULL);
CREATE TABLE MEMBERSHIP_PLANS (plan_id INTEGER PRIMARY KEY, name TEXT NOT NULL, price REAL NOT NULL,
  max_active_rentals INT NOT NULL, duration_days INT NOT NULL);
CREATE TABLE MEMBERS (member_id INTEGER PRIMARY KEY, plan_id INT, full_name TEXT NOT NULL, phone TEXT,
  email TEXT, reg_date TEXT NOT NULL);
CREATE TABLE MEMBER_ACCOUNTS (member_account_id INTEGER PRIMARY KEY, member_id INT NOT NULL UNIQUE,
  login TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL);
CREATE TABLE STAFF (staff_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, position TEXT NOT NULL, hire_date TEXT NOT NULL);
CREATE TABLE ACCOUNTS (account_id INTEGER PRIMARY KEY, staff_id INT NOT NULL UNIQUE, login TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE SHELVES (shelf_id INTEGER PRIMARY KEY, bookcase TEXT NOT NULL, shelf_number INT NOT NULL, [row_number] INT NOT NULL);
CREATE TABLE COPIES (copy_id INTEGER PRIMARY KEY, game_id INT NOT NULL, shelf_id INT NOT NULL,
  condition_status TEXT NOT NULL, purchase_date TEXT NOT NULL, is_on_shelf INT NOT NULL DEFAULT 1);
CREATE TABLE RENTALS (rental_id INTEGER PRIMARY KEY, copy_id INT NOT NULL, member_id INT NOT NULL, staff_id INT NOT NULL,
  rental_date TEXT NOT NULL, due_date TEXT NOT NULL, return_date TEXT, fine_amount REAL NOT NULL DEFAULT 0);
CREATE TABLE TOURNAMENTS (tournament_id INTEGER PRIMARY KEY, game_id INT NOT NULL, event_date TEXT NOT NULL,
  location TEXT, max_participants INT NOT NULL);
CREATE TABLE TOURNAMENT_PARTICIPANTS (tournament_id INT NOT NULL, member_id INT NOT NULL, place INT,
  PRIMARY KEY (tournament_id, member_id));
"""

GAMES = [("Каркассон", "Hans im Glück", 2, 5, 35, 2), ("Колонизаторы (Catan)", "Kosmos", 3, 4, 90, 3),
         ("Codenames", "Czech Games Edition", 2, 8, 15, 1), ("Dixit", "Libellud", 3, 8, 30, 1),
         ("Ticket to Ride", "Days of Wonder", 2, 5, 60, 2), ("Pandemic", "Z-Man Games", 2, 4, 45, 3),
         ("Azul", "Plan B Games", 2, 4, 40, 2), ("Gloomhaven", "Cephalofair Games", 1, 4, 120, 5),
         ("Wingspan", "Stonemaier Games", 1, 5, 70, 3), ("Мафия", "Hobby World", 6, 15, 40, 1),
         ("Манчкин", "Hobby World", 3, 6, 60, 2), ("Scythe", "Stonemaier Games", 1, 5, 115, 4),
         ("Взрывные котята", "Exploding Kittens", 2, 5, 15, 1), ("Бэнг!", "dV Giochi", 4, 7, 30, 1),
         ("Santorini", "Roxley Games", 2, 4, 20, 1), ("Splendor", "Space Cowboys", 2, 4, 30, 2)]
NAMES = ["Галиев Илья Андреевич", "Баранов Владислав Игоревич", "Баранова Алина Михайловна",
         "Валиев Ринат Евгеньевич", "Хасанова Диляра Ильдаровна", "Зиннатуллин Камиль Рустамович",
         "Соколова Ксения Павловна", "Фатхуллин Артур Маратович", "Николаева Полина Сергеевна",
         "Шарипов Тимур Айратович", "Громова Вера Андреевна", "Мухаметов Эмиль Рашидович",
         "Лебедев Роман Олегович", "Исхакова Алсу Радиковна", "Крылов Денис Валерьевич",
         "Миронова Дарья Игоревна"]
PLANS = [("Trial", 0, 1, 7), ("Student", 450, 2, 30), ("Standard", 800, 3, 30),
         ("Family", 2200, 4, 90), ("Premium", 3500, 5, 180), ("VIP", 6000, 8, 365)]
# member_id -> (plan_id, дней назад зарегистрирован)
MEMBER_PLAN = {1: (3, 10), 2: (5, 100), 3: (2, 60), 4: (1, 3), 5: (6, 200), 6: (None, 400), 7: (4, 85)}
PLACES = ["Клуб, зал 1", "Клуб, зал 2", "Кафе «Сова»", "Библиотека им. Тукая", "Клуб, малый зал"]


def ensure_demo_db(path: str) -> None:
    if os.path.exists(path):
        return
    rnd = random.Random(7)
    today = dt.date.today()
    iso = lambda d: d.isoformat()
    con = sqlite3.connect(path)
    con.executescript(DDL)
    con.executemany("INSERT INTO GAMES (title,publisher,min_players,max_players,avg_duration_min,complexity) VALUES (?,?,?,?,?,?)", GAMES)
    con.executemany("INSERT INTO MEMBERSHIP_PLANS (name,price,max_active_rentals,duration_days) VALUES (?,?,?,?)", PLANS)
    pw = security.hash_password("demo")
    for i, name in enumerate(NAMES, 1):
        plan, ago = MEMBER_PLAN.get(i, (rnd.choice([2, 3, 5]), rnd.randint(5, 20)))
        con.execute("INSERT INTO MEMBERS (member_id,plan_id,full_name,phone,email,reg_date) VALUES (?,?,?,?,?,?)",
                    (i, plan, name, f"+7987{rnd.randint(1000000, 9999999)}", f"user{i}@mail.ru", iso(today - dt.timedelta(days=ago))))
        con.execute("INSERT INTO MEMBER_ACCOUNTS (member_id,login,password_hash) VALUES (?,?,?)", (i, f"member_{i}", pw))
    con.execute("INSERT INTO STAFF VALUES (1,'Сидоров Пётр Николаевич','Директор клуба',?)", (iso(today - dt.timedelta(days=1500)),))
    con.execute("INSERT INTO ACCOUNTS VALUES (1,1,'sidorov_admin',?, 'director')", (pw,))
    shelf_ids = []
    sid = 0
    for b in "АБВГ":
        for s in range(1, 5):
            for r in range(1, 9):
                sid += 1
                con.execute("INSERT INTO SHELVES VALUES (?,?,?,?)", (sid, b, s, r))
                shelf_ids.append(sid)
    rnd.shuffle(shelf_ids)
    copies = []
    for gid in range(1, len(GAMES) + 1):
        for _ in range(rnd.randint(1, 4)):
            copies.append((gid, shelf_ids.pop(), rnd.choice(["new", "good", "good", "worn", "damaged"]),
                           iso(today - dt.timedelta(days=rnd.randint(30, 1200)))))
    for i, c in enumerate(copies, 1):
        con.execute("INSERT INTO COPIES VALUES (?,?,?,?,?,1)", (i, *c))
    # открытые аренды: member_id -> сколько игр на руках
    out = {1: 2, 2: 3, 4: 1, 7: 1}
    taken, gids_by_member = set(), {}
    for m, n in out.items():
        for _ in range(n):
            cid = rnd.choice([i for i in range(1, len(copies) + 1) if i not in taken and copies[i - 1][0] not in gids_by_member.get(m, set())])
            taken.add(cid)
            gids_by_member.setdefault(m, set()).add(copies[cid - 1][0])
            ago = rnd.randint(1, 9)
            con.execute("INSERT INTO RENTALS (copy_id,member_id,staff_id,rental_date,due_date) VALUES (?,?,1,?,?)",
                        (cid, m, iso(today - dt.timedelta(days=ago)), iso(today + dt.timedelta(days=10))))
            con.execute("UPDATE COPIES SET is_on_shelf = 0 WHERE copy_id = ?", (cid,))
    # турниры: 10 прошедших + 1 будущий
    for t in range(1, 12):
        gid = rnd.randint(1, len(GAMES))
        when = today + dt.timedelta(days=14) if t == 11 else today - dt.timedelta(days=rnd.randint(8, 420))
        size = rnd.randint(4, 12)
        members = {1, 2, 4, 5, 7} & set(rnd.sample(range(1, 17), 12)) | set(rnd.sample(range(1, 17), size))
        order = list(members)
        rnd.shuffle(order)
        con.execute("INSERT INTO TOURNAMENTS VALUES (?,?,?,?,?)",
                    (t, gid, iso(when), rnd.choice(PLACES), len(order) + rnd.randint(0, 5)))
        for place, m in enumerate(order, 1):
            con.execute("INSERT INTO TOURNAMENT_PARTICIPANTS VALUES (?,?,?)",
                        (t, m, None if t == 11 or (t == 3 and place == len(order)) else place))
    con.commit()
    con.close()
