-- ============================================================
-- Клуб настольных игр — заполнение базы данных тестовыми данными (Версия 3.2.1: штраф = дни просрочки × fine_per_day тарифа участника)
-- СУБД: Microsoft SQL Server (T-SQL)
-- Запускать ПОСЛЕ create_boardgameclub_db_v3.sql.
-- ============================================================
USE BoardGameClub;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;

-- Защита от запуска на БД старой схемы
IF OBJECT_ID('dbo.MEMBER_ACCOUNTS', 'U') IS NULL
    THROW 50001, N'Нет таблицы MEMBER_ACCOUNTS: в БД старая схема. Пересоздайте БД скриптом create_boardgameclub_db_v3.sql.', 1;
IF EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID('dbo.SHELVES') AND name = 'bookcase' AND system_type_id = 175)
    THROW 50002, N'SHELVES.bookcase имеет тип CHAR: кириллица превратится в "?". Пересоздайте БД исправленным create_boardgameclub_db_v3.sql (NCHAR(1)).', 1;

BEGIN TRANSACTION;

DECLARE @today DATE = CAST(GETDATE() AS DATE);

-- ---------- 0. Очистка (в порядке, обратном зависимостям) ----------
DELETE FROM TOURNAMENT_PARTICIPANTS;
DELETE FROM TOURNAMENTS;
DELETE FROM RENTALS;
DELETE FROM COPIES;
DELETE FROM SHELVES;
DELETE FROM MEMBER_ACCOUNTS;
DELETE FROM ACCOUNTS;
DELETE FROM STAFF;
DELETE FROM MEMBERS;
DELETE FROM MEMBERSHIP_PLANS;
DELETE FROM GAME_CATEGORIES;
DELETE FROM GAMES;
DELETE FROM CATEGORIES;

-- Сброс счётчиков IDENTITY. На ЧИСТОЙ таблице (в неё ещё ничего не вставляли) RESEED 0
-- даёт первый id = 0, а не 1, поэтому сброс делается только если счётчик уже использовался.
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.CATEGORIES') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.CATEGORIES', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.GAMES') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.GAMES', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.MEMBERSHIP_PLANS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.MEMBERSHIP_PLANS', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.MEMBERS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.MEMBERS', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.MEMBER_ACCOUNTS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.MEMBER_ACCOUNTS', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.STAFF') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.STAFF', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.ACCOUNTS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.ACCOUNTS', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.SHELVES') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.SHELVES', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.COPIES') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.COPIES', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.RENTALS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.RENTALS', RESEED, 0) WITH NO_INFOMSGS;
IF EXISTS (SELECT 1 FROM sys.identity_columns WHERE object_id = OBJECT_ID('dbo.TOURNAMENTS') AND last_value IS NOT NULL)
    DBCC CHECKIDENT ('dbo.TOURNAMENTS', RESEED, 0) WITH NO_INFOMSGS;

-- ---------- 1. CATEGORIES (11) ----------
INSERT INTO CATEGORIES (name) VALUES
(N'Стратегия'),
(N'Экономическая'),
(N'Party-game'),
(N'Кооперативная'),
(N'Карточная'),
(N'Семейная'),
(N'Фэнтези'),
(N'Дедукция'),
(N'Хоррор'),
(N'Абстрактная'),
(N'Детская');

-- ---------- 2. GAMES (30) ----------
INSERT INTO GAMES (title, publisher, min_players, max_players, avg_duration_min, complexity) VALUES
(N'Каркассон', N'Hans im Glück', 2, 5, 35, 2),
(N'Колонизаторы (Catan)', N'Kosmos', 3, 4, 90, 3),
(N'Codenames', N'Czech Games Edition', 2, 8, 15, 1),
(N'Dixit', N'Libellud', 3, 8, 30, 1),
(N'Ticket to Ride', N'Days of Wonder', 2, 5, 60, 2),
(N'Pandemic', N'Z-Man Games', 2, 4, 45, 3),
(N'Azul', N'Plan B Games', 2, 4, 40, 2),
(N'Gloomhaven', N'Cephalofair Games', 1, 4, 120, 5),
(N'Terraforming Mars', N'FryxGames', 1, 5, 120, 4),
(N'Wingspan', N'Stonemaier Games', 1, 5, 70, 3),
(N'Мафия', N'Hobby World', 6, 15, 40, 1),
(N'Манчкин', N'Hobby World', 3, 6, 60, 2),
(N'Spirit Island', N'Greater Than Games', 1, 4, 120, 5),
(N'7 Wonders', N'Repos Production', 2, 7, 30, 3),
(N'Scythe', N'Stonemaier Games', 1, 5, 115, 4),
(N'Dominion', N'Rio Grande Games', 2, 4, 30, 2),
(N'Взрывные котята', N'Exploding Kittens', 2, 5, 15, 1),
(N'Twilight Imperium', N'Fantasy Flight Games', 3, 6, 480, 5),
(N'Root', N'Leder Games', 2, 4, 90, 4),
(N'Brass: Birmingham', N'Roxley Games', 2, 4, 120, 4),
(N'Ужас Аркхэма', N'Fantasy Flight Games', 1, 6, 120, 4),
(N'Особняки безумия', N'Fantasy Flight Games', 1, 5, 150, 4),
(N'Бэнг!', N'dV Giochi', 4, 7, 30, 1),
(N'Alias', N'Tactic', 4, 12, 30, 1),
(N'Detective: Modern Crime', N'Portal Games', 1, 5, 120, 3),
(N'Patchwork', N'Lookout Games', 2, 2, 30, 2),
(N'Santorini', N'Roxley Games', 2, 4, 20, 1),
(N'Splendor', N'Space Cowboys', 2, 4, 30, 2),
(N'Agricola', N'Lookout Games', 1, 5, 150, 4),
(N'Just One', N'Repos Production', 3, 7, 20, 1);

-- ---------- 3. GAME_CATEGORIES (65) ----------
INSERT INTO GAME_CATEGORIES (game_id, category_id) VALUES
(1, 1), (1, 6),
(2, 1), (2, 2), (2, 6),
(3, 3), (3, 8),
(4, 3), (4, 6),
(5, 6), (5, 1),
(6, 4), (6, 1),
(7, 6), (7, 10),
(8, 4), (8, 7), (8, 1),
(9, 1), (9, 2), (9, 5),
(10, 5), (10, 6),
(11, 3), (11, 8), (11, 5),
(12, 5), (12, 7), (12, 3),
(13, 4), (13, 7), (13, 1),
(14, 5), (14, 1),
(15, 1), (15, 2),
(17, 5), (17, 3), (17, 6),
(18, 1),
(19, 1), (19, 7),
(20, 1), (20, 2),
(21, 9), (21, 4), (21, 7),
(22, 9), (22, 4), (22, 8),
(23, 5), (23, 3),
(24, 3),
(25, 8), (25, 4),
(26, 10), (26, 6),
(27, 10),
(28, 2), (28, 5), (28, 6),
(29, 2), (29, 1),
(30, 3), (30, 4);

-- ---------- 4. MEMBERSHIP_PLANS (6) ----------
INSERT INTO MEMBERSHIP_PLANS (name, price, max_active_rentals, duration_days, max_days_for_rent, fine_per_day) VALUES
(N'Trial', 0, 1, 7, 7, 40),
(N'Student', 450, 2, 30, 14, 20),
(N'Standard', 800, 3, 30, 14, 30),
(N'Family', 2200, 4, 90, 28, 25),
(N'Premium', 3500, 5, 180, 60, 20),
(N'VIP', 6000, 8, 365, 120, 10);

-- ---------- 5. MEMBERS (75) ----------
-- reg_date = начало подписки. Активна, если duration_days - (сегодня - reg_date) > 0.
-- ~70% участников с активной подпиской, остальные expired (plan_id оставлен — его обнуляет
-- функция пересчёта сроков при запуске приложения). reg_date всегда раньше первой аренды/турнира.
INSERT INTO MEMBERS (plan_id, full_name, phone, email, reg_date)
SELECT plan_id, full_name, phone, email, DATEADD(DAY, -reg_days_ago, @today)
FROM (VALUES
(1, 4, N'Галиев Илья Андреевич', '+79878875326', 'galiev.i@inbox.ru', 70),
(2, 6, N'Баранов Владислав Игоревич', '+79439420478', 'baranov.v@outlook.com', 278),
(3, 6, N'Баранова Алина Михайловна', '+79631155640', 'baranov.a@yandex.ru', 220),
(4, 3, N'Валиев Ринат Евгеньевич', '+79615363930', 'valiev.r@yandex.ru', 537),
(5, 6, N'Нуриев Егор Дмитриевич', '+79678678186', 'nuriev.e@yandex.ru', 363),
(6, 6, N'Исаев Кирилл Артурович', '+79699038740', 'isaev.k@gmail.com', 328),
(7, 5, N'Нуриева Ксения Андреевна', '+79693455491', 'nuriev.k@gmail.com', 610),
(8, 6, N'Волкова Анна Артуровна', '+79992393608', 'volkov.a@outlook.com', 339),
(9, 6, N'Петров Глеб Павлович', '+79436993671', 'petrov.g@inbox.ru', 348),
(10, 5, N'Шарипов Павел Алексеевич', NULL, 'sharipov.p@outlook.com', 171),
(11, 6, N'Фазылова Алиса Сергеевна', '+79433686393', 'fazylov.a@bk.ru', 268),
(12, 3, N'Киселёва Регина Ильдаровна', '+79379724671', 'kiselev.r@bk.ru', 28),
(13, 4, N'Лебедев Роман Сергеевич', '+79676929115', 'lebedev.r@mail.ru', 40),
(14, NULL, N'Попова Анна Евгеньевна', '+79436094766', 'popov.a@yandex.ru', 470),
(15, 3, N'Егоров Тимур Артурович', '+79213864434', 'egorov.t@outlook.com', 15),
(16, 3, N'Соловьёва Алина Владимировна', '+79214914569', 'solovev.a@bk.ru', 1),
(17, 1, N'Васильев Артём Иванович', '+79431808451', 'vasilev.a@mail.ru', 1),
(18, 3, N'Захарова Ульяна Александровна', '+79439890860', 'zakharov.u@gmail.com', 1),
(19, 6, N'Козлова Екатерина Ивановна', '+79638136260', 'kozlov.e@bk.ru', 296),
(20, 3, N'Морозов Роман Игоревич', '+79673930894', 'morozov.r@gmail.com', 19),
(21, 3, N'Хабибуллин Михаил Артурович', '+79679712997', 'khabibullin.m@gmail.com', 19),
(22, 5, N'Александров Сергей Михайлович', '+79172562287', 'aleksandrov.s@gmail.com', 130),
(23, 3, N'Поляков Егор Иванович', NULL, 'polyakov.e@mail.ru', 400),
(24, 2, N'Борисова Ольга Павловна', NULL, 'borisov.o@outlook.com', 10),
(25, NULL, N'Фролов Владислав Алексеевич', '+79632617839', 'frolov.v@mail.ru', 456),
(26, 2, N'Михайлов Глеб Олегович', '+79372783754', 'mikhaylov.g@kai.ru', 24),
(27, 4, N'Новиков Михаил Владимирович', '+79635297049', 'novikov.m@gmail.com', 89),
(28, 1, N'Сергеев Егор Александрович', '+79274946427', 'sergeev.e@mail.ru', 1),
(29, 1, N'Алексеев Владислав Олегович', '+79871637716', 'alekseev.v@yandex.ru', 4),
(30, 4, N'Борисов Айдар Артурович', '+79433003874', 'borisov.a@bk.ru', 451),
(31, 2, N'Фазылов Владислав Павлович', '+79695896957', 'fazylov.v@kai.ru', 478),
(32, 3, N'Сафин Александр Игоревич', '+79675857938', 'safin.a@inbox.ru', 17),
(33, 5, N'Хабибуллин Никита Александрович', NULL, 'khabibullin.n@kai.ru', 164),
(34, 2, N'Семёнова Екатерина Андреевна', '+79173108593', 'semenov.e@mail.ru', 29),
(35, 6, N'Гусев Александр Ильдарович', '+79213118925', 'gusev.a@kai.ru', 211),
(36, 1, N'Антонов Илья Ильдарович', '+79613100642', 'antonov.i@inbox.ru', 4),
(37, 3, N'Жуков Кирилл Алексеевич', '+79171278431', 'zhukov.k@gmail.com', 24),
(38, 5, N'Хабибуллин Кирилл Владимирович', '+79432500668', 'khabibullin.k@gmail.com', 148),
(39, 6, N'Исаева Полина Владимировна', '+79996326731', 'isaev.p@inbox.ru', 326),
(40, 3, N'Смирнова Диана Николаевна', '+79174721835', 'smirnov.d@bk.ru', 23),
(41, 3, N'Баранова Вероника Олеговна', '+79995626517', 'baranov.v@gmail.com', 391),
(42, 1, N'Медведева Ксения Артуровна', '+79878953451', 'medvedev.k@inbox.ru', 3),
(43, 2, N'Куликов Андрей Евгеньевич', '+79176946386', 'kulikov.a@kai.ru', 476),
(44, 1, N'Куликова Мария Ивановна', '+79637254443', 'kulikov.m@mail.ru', 6),
(45, NULL, N'Козлова Вероника Андреевна', '+79994642712', 'kozlov.v@mail.ru', 324),
(46, 3, N'Жукова Юлия Ивановна', '+79272435068', 'zhukov.y@outlook.com', 29),
(47, 5, N'Полякова Лейсан Павловна', '+79631697740', 'polyakov.l@kai.ru', 179),
(48, 4, N'Захарова Екатерина Игоревна', '+79995791217', 'zakharov.e@yandex.ru', 282),
(49, 2, N'Тарасов Артём Александрович', '+79219053266', 'tarasov.a@kai.ru', 276),
(50, 5, N'Андреев Денис Александрович', '+79376279323', 'andreev.d@kai.ru', 173),
(51, 2, N'Попов Сергей Александрович', '+79672067037', 'popov.s@kai.ru', 29),
(52, NULL, N'Николаев Айдар Николаевич', '+79276474258', 'nikolaev.a@gmail.com', 506),
(53, 2, N'Фёдоров Роман Павлович', '+79216058251', 'fedorov.r@kai.ru', 391),
(54, 5, N'Зиннатуллин Тимур Андреевич', '+79995144422', 'zinnatullin.t@outlook.com', 177),
(55, 3, N'Валиева Алсу Олеговна', '+79272474161', 'valiev.a@mail.ru', 546),
(56, 3, N'Кузьмина Ирина Николаевна', '+79678257766', 'kuzmin.i@gmail.com', 22),
(57, 5, N'Максимова Татьяна Евгеньевна', '+79673965259', 'maksimov.t@bk.ru', 351),
(58, NULL, N'Яковлева Вероника Олеговна', '+79697402649', 'yakovlev.v@yandex.ru', 227),
(59, NULL, N'Павлов Егор Павлович', '+79276369288', 'pavlov.e@yandex.ru', 282),
(60, 1, N'Миннуллина Полина Алексеевна', '+79435499261', 'minnullin.p@outlook.com', 5),
(61, 4, N'Степанов Марат Андреевич', '+79638685037', 'stepanov.m@yandex.ru', 424),
(62, 6, N'Кузнецов Марат Владимирович', '+79437872957', 'kuznetsov.m@kai.ru', 326),
(63, 1, N'Нуриев Владислав Михайлович', '+79676543955', 'nuriev.v@bk.ru', 4),
(64, 1, N'Макарова Анна Павловна', '+79633191090', 'makarov.a@outlook.com', 3),
(65, 1, N'Хабибуллина Ирина Евгеньевна', '+79671197199', 'khabibullin.i@bk.ru', 6),
(66, 3, N'Егорова Милана Павловна', '+79174510199', 'egorov.m@yandex.ru', 22),
(67, 5, N'Медведев Максим Михайлович', '+79172603776', NULL, 309),
(68, 6, N'Яковлев Арсений Михайлович', NULL, 'yakovlev.a@outlook.com', 313),
(69, 5, N'Хабибуллин Павел Алексеевич', '+79175544522', 'khabibullin.p@mail.ru', 166),
(70, 3, N'Никитин Марат Николаевич', '+79436725494', 'nikitin.m@bk.ru', 391),
(71, 1, N'Галиев Кирилл Евгеньевич', '+79631615983', 'galiev.k@yandex.ru', 5),
(72, NULL, N'Галиев Матвей Павлович', NULL, 'galiev.m@bk.ru', 290),
(73, 6, N'Баранов Михаил Михайлович', '+79177893064', 'baranov.m@outlook.com', 351),
(74, 3, N'Исаева Милана Игоревна', '+79212522000', 'isaev.m@bk.ru', 561),
(75, 5, N'Максимова Ульяна Владимировна', '+79436697697', 'maksimov.u@kai.ru', 173)
) AS v(rn, plan_id, full_name, phone, email, reg_days_ago)
ORDER BY rn;

-- ---------- 6. MEMBER_ACCOUNTS (Аккаунты для участников) ----------
-- #1
--INSERT INTO MEMBER_ACCOUNTS (member_id, login, password_hash)
--SELECT member_id, 
--       'member_' + CAST(member_id AS VARCHAR(10)), 
--       'HASH_MEMBER_' + CAST(member_id AS VARCHAR(10))
--FROM MEMBERS;

INSERT INTO MEMBER_ACCOUNTS (member_id, login, password_hash)
SELECT member_id,
       'member_' + CAST(member_id AS VARCHAR(10)),
       -- пароль = логин + '123' (например, member_17123); SHA-256 без соли, hex в нижнем регистре
       LOWER(
            CONVERT(VARCHAR(64),
       -- HASHBYTES('SHA2_256', 'member_' + CAST(member_id AS VARCHAR(10)) + '_2026')
                HASHBYTES('SHA2_256', 'member_' + CAST(member_id AS VARCHAR(10)) + '123'),
             2)
            )
       --| Style | Результат для binary → varchar |
       -- | ----- | ------------------------------ |
       -- | 1     | hex-строка с префиксом 0x      |
       -- | 2     | hex-строка без 0x              |
FROM MEMBERS;

-- ---------- 7. STAFF (12 сотрудников) ----------
INSERT INTO STAFF (full_name, position, hire_date)
SELECT full_name, position, DATEADD(DAY, -hired_days_ago, @today)
FROM (VALUES
(1, N'Сидоров Пётр Николаевич', N'Директор клуба', 1500),
(2, N'Кузнецова Ольга Викторовна', N'Менеджер клуба', 1300),
(3, N'Морозов Артём Дмитриевич', N'Администратор', 1100),
(4, N'Белова Екатерина Андреевна', N'Администратор', 900),
(5, N'Орлов Илья Сергеевич', N'Мастер игр', 800),
(6, N'Тихонова Мария Павловна', N'Кассир', 700),
(7, N'Громов Даниил Алексеевич', N'Мастер игр', 600),
(8, N'Лебедева София Романовна', N'Менеджер по турнирам', 500),
(9, N'Воронин Кирилл Евгеньевич', N'Технический специалист', 450),
(10, N'Никитина Алиса Георгиевна', N'Администратор', 300),
(11, N'Захаров Максим Игоревич', N'Администратор зала', 150),
(12, N'Ким Анастасия Ильинична', N'Стажёр', 20)
) AS v(rn, full_name, position, hired_days_ago)
ORDER BY rn;

-- ---------- 8. ACCOUNTS (Учётные записи персонала с новыми ролями) ----------
-- Допустимые роли: 'director', 'manager', 'manager_games', 'manager_tournaments', 'intern'
INSERT INTO ACCOUNTS (staff_id, login, password_hash, role)
SELECT v.staff_id,
       v.login,
       --LOWER(CONVERT(VARCHAR(64), HASHBYTES('SHA2_256', v.login + '_2026'), 2)
       LOWER(
            CONVERT(
                    VARCHAR(64), 
                    HASHBYTES('SHA2_256', v.login + '123'),
                    2
                )
            ),
       v.role
FROM (VALUES
    (1,  'sidorov_admin',  'director'),
    (2,  'kuznetsova_mgr', 'manager_games'),
    (3,  'morozov_a',      'manager'),
    (4,  'belova_e',       'manager'),
    (5,  'orlov_gm',       'manager_games'),
    (6,  'tikhonova_m',    'manager'),
    (7,  'gromov_gm',      'manager_games'),
    (8,  'lebedeva_s',     'manager_tournaments'),
    (9,  'voronin_it',     'manager'),
    (10, 'nikitina_a',     'manager'),
    (11, 'zakharov_m',     'manager'),
    (12, 'kim_intern',     'intern')
) AS v(staff_id, login, role);

-- ---------- 9. SHELVES (128 позиций: шкафы А-Г × полки 1-4 × ряды 1-8) ----------
-- Буквы шкафов заданы кодами NCHAR (А=1040, Б=1041, В=1042, Г=1043), чтобы не зависеть
-- от кодировки файла и collation. shelf_id = (№шкафа-1)*32 + (полка-1)*8 + ряд.
INSERT INTO SHELVES (bookcase, shelf_number, row_number)
SELECT b.ch, s.n, r.n
FROM (VALUES (1, NCHAR(1040)), (2, NCHAR(1041)), (3, NCHAR(1042)), (4, NCHAR(1043))) AS b(ord, ch)
CROSS JOIN (VALUES (1), (2), (3), (4)) AS s(n)
CROSS JOIN (VALUES (1), (2), (3), (4), (5), (6), (7), (8)) AS r(n)
ORDER BY b.ord, s.n, r.n;

-- ---------- 10. COPIES (64 экземпляра игр) ----------
-- shelf_id выбран случайно (без повторов) из 128 позиций SHELVES, независимо от категории игры.
-- Twilight Imperium (id=18) — в каталоге, но экземпляров ещё нет (заказана).
-- is_on_shelf = 0 только у экземпляров с незакрытой арендой (см. RENTALS).
INSERT INTO COPIES (game_id, shelf_id, condition_status, purchase_date, is_on_shelf)
SELECT game_id, shelf_id, condition_status, DATEADD(DAY, -bought_days_ago, @today), is_on_shelf
FROM (VALUES
(1, 1, 91, 'good', 1295, 1), -- Каркассон
(2, 1, 75, 'good', 968, 1), -- Каркассон
(3, 1, 37, 'damaged', 495, 1), -- Каркассон
(4, 1, 110, 'new', 24, 0), -- Каркассон
(5, 2, 23, 'good', 87, 0), -- Колонизаторы (Catan)
(6, 2, 7, 'worn', 1121, 0), -- Колонизаторы (Catan)
(7, 2, 121, 'new', 56, 0), -- Колонизаторы (Catan)
(8, 2, 106, 'good', 434, 0), -- Колонизаторы (Catan)
(9, 3, 31, 'worn', 1169, 0), -- Codenames
(10, 3, 30, 'good', 843, 0), -- Codenames
(11, 3, 120, 'worn', 809, 0), -- Codenames
(12, 4, 1, 'worn', 922, 0), -- Dixit
(13, 4, 92, 'good', 517, 1), -- Dixit
(14, 4, 122, 'good', 208, 1), -- Dixit
(15, 5, 70, 'good', 1088, 1), -- Ticket to Ride
(16, 5, 17, 'worn', 1115, 1), -- Ticket to Ride
(17, 5, 8, 'good', 79, 1), -- Ticket to Ride
(18, 6, 26, 'new', 15, 0), -- Pandemic
(19, 6, 25, 'worn', 984, 1), -- Pandemic
(20, 6, 40, 'new', 92, 1), -- Pandemic
(21, 7, 82, 'new', 96, 1), -- Azul
(22, 7, 90, 'good', 398, 1), -- Azul
(23, 7, 85, 'worn', 1058, 0), -- Azul
(24, 8, 80, 'good', 710, 0), -- Gloomhaven
(25, 8, 14, 'good', 759, 0), -- Gloomhaven
(26, 9, 95, 'damaged', 990, 1), -- Terraforming Mars
(27, 9, 125, 'damaged', 494, 1), -- Terraforming Mars
(28, 10, 97, 'good', 568, 1), -- Wingspan
(29, 10, 20, 'good', 976, 1), -- Wingspan
(30, 10, 66, 'good', 816, 1), -- Wingspan
(31, 11, 15, 'new', 64, 0), -- Мафия
(32, 11, 28, 'good', 1248, 1), -- Мафия
(33, 12, 76, 'worn', 770, 1), -- Манчкин
(34, 12, 58, 'worn', 924, 1), -- Манчкин
(35, 12, 117, 'good', 1076, 1), -- Манчкин
(36, 13, 96, 'worn', 362, 0), -- Spirit Island
(37, 14, 98, 'good', 765, 1), -- 7 Wonders
(38, 14, 48, 'good', 406, 1), -- 7 Wonders
(39, 15, 19, 'worn', 1167, 1), -- Scythe
(40, 15, 127, 'worn', 759, 1), -- Scythe
(41, 16, 45, 'good', 1300, 0), -- Dominion
(42, 16, 61, 'worn', 1245, 0), -- Dominion
(43, 17, 112, 'good', 1196, 1), -- Взрывные котята
(44, 17, 86, 'good', 1186, 1), -- Взрывные котята
(45, 17, 107, 'good', 947, 1), -- Взрывные котята
(46, 19, 84, 'new', 82, 1), -- Root
(47, 19, 59, 'worn', 895, 1), -- Root
(48, 20, 9, 'good', 1295, 1), -- Brass: Birmingham
(49, 21, 104, 'good', 209, 1), -- Ужас Аркхэма
(50, 21, 73, 'good', 1154, 1), -- Ужас Аркхэма
(51, 22, 29, 'good', 472, 1), -- Особняки безумия
(52, 23, 99, 'good', 213, 1), -- Бэнг!
(53, 23, 77, 'good', 389, 1), -- Бэнг!
(54, 24, 43, 'new', 91, 0), -- Alias
(55, 24, 13, 'good', 351, 1), -- Alias
(56, 25, 124, 'good', 157, 0), -- Detective: Modern Crime
(57, 26, 56, 'new', 58, 1), -- Patchwork
(58, 26, 54, 'good', 997, 1), -- Patchwork
(59, 27, 12, 'good', 39, 1), -- Santorini
(60, 28, 55, 'good', 520, 0), -- Splendor
(61, 28, 108, 'damaged', 455, 1), -- Splendor
(62, 29, 6, 'worn', 353, 1), -- Agricola
(63, 30, 113, 'worn', 1017, 1), -- Just One
(64, 30, 50, 'new', 17, 1)  -- Just One
) AS v(rn, game_id, shelf_id, condition_status, bought_days_ago, is_on_shelf)
ORDER BY rn;

-- ---------- 11. RENTALS (110 аренд) ----------
INSERT INTO RENTALS (copy_id, member_id, staff_id, rental_date, due_date, return_date, fine_amount)
SELECT copy_id, member_id, staff_id,
       DATEADD(DAY, -days_ago, @today),
       DATEADD(DAY, term_days - days_ago, @today),
       CASE WHEN returned_after IS NULL THEN NULL ELSE DATEADD(DAY, returned_after - days_ago, @today) END,
       fine_amount
FROM (VALUES
(1, 53, 5, 8, 340, 14, 13, 0),
(2, 37, 6, 4, 317, 21, 10, 0),
(3, 53, 4, 5, 288, 14, 2, 0),
(4, 50, 2, 2, 217, 14, 0, 0),
(5, 58, 3, 2, 212, 14, 41, 270),
(6, 8, 7, 6, 208, 14, 19, 100),
(7, 32, 6, 4, 205, 14, 23, 90),
(8, 9, 6, 6, 202, 14, 19, 50),
(9, 38, 5, 5, 199, 14, 1, 0),
(10, 37, 2, 4, 189, 14, 21, 70),
(11, 6, 6, 6, 183, 21, 1, 0),
(12, 2, 3, 3, 179, 14, 2, 0),
(13, 27, 6, 6, 170, 7, 7, 0),
(14, 3, 8, 2, 167, 21, 18, 0),
(15, 63, 3, 3, 163, 14, 11, 0),
(16, 19, 3, 3, 159, 7, 7, 0),
(17, 2, 6, 4, 139, 14, 7, 0),
(18, 63, 2, 6, 135, 14, 34, 200),
(19, 32, 9, 4, 131, 14, 13, 0),
(20, 43, 2, 2, 128, 14, 11, 0),
(21, 10, 10, 10, 124, 7, 10, 60),
(22, 12, 2, 6, 121, 7, 8, 10),
(23, 8, 7, 4, 120, 21, 21, 0),
(24, 6, 10, 10, 102, 14, 7, 0),
(25, 3, 4, 4, 101, 14, 17, 90),
(26, 52, 8, 8, 94, 7, 7, 0),
(27, 28, 3, 3, 94, 21, 0, 0),
(28, 33, 6, 6, 93, 14, 1, 0),
(29, 63, 9, 11, 90, 14, 7, 0),
(30, 53, 2, 2, 88, 14, 1, 0),
(31, 11, 10, 10, 87, 7, 7, 0),
(32, 62, 2, 2, 87, 7, 7, 0),
(33, 34, 10, 10, 84, 21, 3, 0),
(34, 9, 4, 4, 83, 14, 11, 0),
(35, 23, 2, 2, 82, 14, 20, 60),
(36, 24, 8, 8, 79, 14, 1, 0),
(37, 5, 6, 6, 76, 7, 7, 0),
(38, 60, 2, 2, 74, 7, 2, 0),
(39, 17, 6, 6, 72, 14, 14, 0),
(40, 9, 10, 10, 69, 14, 7, 0),
(41, 28, 1, 1, 68, 14, 13, 0),
(42, 13, 5, 7, 68, 14, 16, 20),
(43, 14, 10, 10, 66, 7, 9, 40),
(44, 30, 2, 2, 66, 14, 14, 0),
(45, 46, 2, 2, 65, 14, 0, 0),
(46, 35, 11, 11, 64, 7, 9, 20),
(47, 61, 3, 3, 64, 14, 14, 0),
(48, 5, 11, 11, 63, 14, 14, 0),
(49, 44, 6, 4, 61, 7, 3, 0),
(50, 21, 6, 2, 57, 21, 21, 0),
(51, 43, 11, 11, 53, 7, 11, 40),
(52, 22, 4, 4, 52, 14, 16, 60),
(53, 34, 5, 5, 52, 14, 18, 40),
(54, 28, 2, 2, 51, 14, 1, 0),
(55, 26, 6, 2, 50, 14, 20, 60),
(56, 1, 1, 1, 49, 7, 2, 0),
(57, 45, 2, 4, 48, 7, 16, 90),
(58, 15, 3, 3, 47, 21, 21, 0),
(59, 12, 2, 2, 45, 14, 0, 0),
(60, 38, 5, 6, 44, 14, 7, 0),
(61, 1, 2, 2, 41, 14, 13, 0),
(62, 52, 10, 10, 41, 14, 41, 540),
(63, 6, 4, 4, 37, 7, 7, 0),
(64, 46, 1, 4, 35, 7, 10, 75),
(65, 53, 2, 2, 34, 7, 4, 0),
(66, 32, 10, 2, 34, 7, 22, 300),
(67, 11, 2, 2, 31, 7, 0, 0),
(68, 34, 2, 2, 26, 14, 3, 0),
(69, 20, 4, 4, 26, 14, 26, 360),
(70, 21, 2, 2, 24, 14, 0, 0),
(71, 6, 4, 4, 23, 14, 3, 0),
(72, 4, 6, 6, 22, 14, NULL, 0),
(73, 41, 3, 3, 22, 14, NULL, 0),
(74, 11, 9, 2, 21, 21, NULL, 0),
(75, 5, 3, 3, 21, 14, 7, 0),
(76, 63, 8, 8, 20, 14, 7, 0),
(77, 7, 5, 5, 19, 14, NULL, 0),
(78, 30, 6, 6, 18, 7, 4, 0),
(79, 33, 2, 6, 18, 7, 6, 0),
(80, 8, 2, 4, 16, 14, NULL, 0),
(81, 2, 4, 4, 16, 7, 7, 0),
(82, 19, 6, 6, 16, 7, 4, 0),
(83, 9, 2, 2, 15, 7, NULL, 0),
(84, 39, 5, 6, 15, 14, 15, 10),
(85, 28, 2, 2, 14, 14, 14, 0),
(86, 55, 5, 5, 14, 14, 14, 0),
(87, 5, 3, 3, 13, 7, NULL, 0),
(88, 23, 3, 3, 13, 14, NULL, 0),
(89, 42, 10, 10, 12, 14, NULL, 0),
(90, 36, 5, 5, 12, 14, NULL, 0),
(91, 37, 4, 4, 12, 7, 7, 0),
(92, 24, 10, 10, 11, 7, NULL, 0),
(93, 14, 2, 2, 11, 7, 3, 0),
(94, 12, 2, 2, 10, 7, 2, 0),
(95, 18, 3, 3, 8, 7, NULL, 0),
(96, 43, 2, 12, 8, 14, 0, 0),
(97, 50, 10, 10, 8, 7, 8, 20),
(98, 17, 2, 2, 7, 7, 7, 0),
(99, 25, 5, 5, 6, 14, NULL, 0),
(100, 54, 8, 6, 6, 7, NULL, 0),
(101, 59, 3, 3, 6, 7, 1, 0),
(102, 19, 3, 3, 6, 14, 1, 0),
(103, 6, 3, 3, 5, 7, NULL, 0),
(104, 10, 9, 3, 5, 14, NULL, 0),
(105, 60, 3, 3, 4, 14, NULL, 0),
(106, 56, 5, 5, 3, 14, NULL, 0),
(107, 12, 9, 12, 3, 14, NULL, 0),
(108, 37, 2, 2, 3, 7, 3, 0),
(109, 32, 3, 3, 2, 7, 1, 0),
(110, 31, 3, 3, 1, 7, NULL, 0)
) AS v(rn, copy_id, member_id, staff_id, days_ago, term_days, returned_after, fine_amount)
ORDER BY rn;

-- ---------- 12. TOURNAMENTS (26 турниров) ----------
INSERT INTO TOURNAMENTS (game_id, event_date, location, max_participants)
SELECT game_id, DATEADD(DAY, -days_ago, @today), location, max_participants
FROM (VALUES
(1, 1, 300, N'Клуб, зал №1', 16),
(2, 2, 280, N'Клуб, зал №1', 12),
(3, 11, 262, N'Клуб, зал №2', 20),
(4, 3, 240, N'Клуб, зал №2', 12),
(5, 5, 221, N'Клуб, зал №1', 8),
(6, 7, 205, N'Клуб, зал №1', 8),
(7, 4, 190, N'Клуб, зал №2', 16),
(8, 28, 172, N'Клуб, зал №1', 8),
(9, 1, 155, N'Клуб, зал №2', 16),
(10, 11, 140, N'Клуб, VIP-комната', 20),
(11, 2, 126, N'Клуб, зал №1', 12),
(12, 27, 111, N'Клуб, зал №1', 8),
(13, 12, 98, N'Клуб, зал №2', 10),
(14, 14, 84, N'Клуб, зал №1', 7),
(15, 23, 70, N'Летняя веранда', 14),
(16, 26, 60, NULL, 8),
(17, 3, 49, N'Клуб, зал №2', 12),
(18, 7, 38, N'Клуб, зал №1', 8),
(19, 28, 27, N'Клуб, зал №1', 8),
(20, 11, 17, N'Летняя веранда', 20),
(21, 17, 8, N'Клуб, зал №2', 10),
(22, 2, 0, N'Клуб, зал №1', 12),
(23, 1, -6, N'Клуб, зал №1', 16),
(24, 5, -13, N'Клуб, зал №2', 8),
(25, 4, -21, N'Клуб, зал №2', 16),
(26, 27, -35, N'Клуб, VIP-комната', 8)
) AS v(rn, game_id, days_ago, location, max_participants)
ORDER BY rn;

-- ---------- 13. TOURNAMENT_PARTICIPANTS (217 записей) ----------
INSERT INTO TOURNAMENT_PARTICIPANTS (tournament_id, member_id, place) VALUES
(1, 8, 1), (1, 9, 5), (1, 23, 6), (1, 25, 12), (1, 30, 3), (1, 39, 7), (1, 43, 8), (1, 53, 9), (1, 55, 4), (1, 61, 10), (1, 73, 2), (1, 74, 11),
(2, 7, 9), (2, 25, 10), (2, 30, 3), (2, 43, 5), (2, 55, 1), (2, 57, 7), (2, 68, 6), (2, 72, 2), (2, 73, 4), (2, 74, 8),
(3, 8, 3), (3, 11, 4), (3, 25, 14), (3, 30, 1), (3, 31, 13), (3, 41, 11), (3, 43, 8), (3, 48, 7), (3, 49, 10), (3, 55, 6), (3, 61, 9), (3, 67, 15), (3, 68, 12), (3, 70, NULL), (3, 72, 5), (3, 73, 2),
(4, 11, 6), (4, 30, 3), (4, 43, 7), (4, 48, 2), (4, 55, 1), (4, 61, 8), (4, 72, 4), (4, 73, 5),
(5, 8, 2), (5, 11, 1), (5, 19, 5), (5, 61, 4), (5, 72, 3),
(6, 8, 2), (6, 9, 6), (6, 30, 3), (6, 35, 7), (6, 43, 5), (6, 55, 1), (6, 61, 8), (6, 72, 4),
(7, 8, 1), (7, 9, 9), (7, 19, 8), (7, 30, 2), (7, 41, 10), (7, 43, 6), (7, 48, 3), (7, 55, 5), (7, 61, 7), (7, 62, 11), (7, 73, 4),
(8, 9, 3), (8, 30, 1), (8, 43, 4), (8, 48, 2),
(9, 8, 7), (9, 11, 4), (9, 19, 10), (9, 30, 2), (9, 33, 6), (9, 43, 8), (9, 48, 1), (9, 50, 9), (9, 53, 13), (9, 61, 12), (9, 69, 11), (9, 72, 3), (9, 73, 5), (9, 75, 14),
(10, 7, 17), (10, 8, 4), (10, 9, 13), (10, 11, 1), (10, 30, 2), (10, 33, 5), (10, 39, 9), (10, 43, 10), (10, 47, NULL), (10, 48, 3), (10, 49, 16), (10, 50, 8), (10, 55, 6), (10, 61, 14), (10, 62, 15), (10, 68, 12), (10, 72, 7), (10, 75, 11),
(11, 7, 10), (11, 8, 6), (11, 22, 7), (11, 33, 5), (11, 38, 12), (11, 43, 8), (11, 48, 3), (11, 55, 1), (11, 61, 9), (11, 70, 11), (11, 72, 4), (11, 73, 2),
(12, 31, 2), (12, 48, 1),
(13, 11, 1), (13, 19, NULL), (13, 22, 3), (13, 30, 2), (13, 41, 4), (13, 75, 5),
(14, 8, 1), (14, 11, 3), (14, 27, 7), (14, 39, 6), (14, 43, 4), (14, 69, 5), (14, 72, 2),
(15, 8, 1), (15, 30, 4), (15, 33, 5), (15, 39, 6), (15, 48, 3), (15, 55, 2), (15, 62, 7),
(16, 9, 3), (16, 30, 1), (16, 72, 2),
(17, 11, 5), (17, 22, 7), (17, 25, 12), (17, 30, 3), (17, 31, 10), (17, 48, 1), (17, 50, 8), (17, 55, 6), (17, 67, 9), (17, 72, 2), (17, 73, 4), (17, 75, 11),
(18, 11, 1), (18, 33, 3), (18, 43, 4), (18, 58, 5), (18, 67, 6), (18, 73, 2),
(19, 11, 2), (19, 33, 5), (19, 34, 4), (19, 48, 1), (19, 55, 3),
(20, 7, 12), (20, 8, 3), (20, 11, 6), (20, 25, 13), (20, 27, 11), (20, 33, 7), (20, 47, 9), (20, 48, 5), (20, 55, 4), (20, 61, 8), (20, 70, 10), (20, 72, 1), (20, 73, 2),
(21, 8, 4), (21, 11, 6), (21, 24, 8), (21, 33, 2), (21, 34, 5), (21, 48, 7), (21, 49, 9), (21, 55, 3), (21, 72, 1),
(22, 8, NULL), (22, 11, NULL), (22, 30, NULL), (22, 33, NULL), (22, 55, NULL), (22, 57, NULL), (22, 61, NULL), (22, 73, NULL), (22, 74, NULL),
(23, 8, NULL), (23, 11, NULL), (23, 17, NULL), (23, 30, NULL), (23, 33, NULL), (23, 34, NULL), (23, 72, NULL),
(24, 8, NULL), (24, 17, NULL), (24, 27, NULL), (24, 31, NULL), (24, 48, NULL), (24, 55, NULL), (24, 61, NULL), (24, 72, NULL),
(25, 7, NULL), (25, 30, NULL), (25, 57, NULL),
(26, 33, NULL), (26, 48, NULL);

COMMIT TRANSACTION;
GO

-- ============================================================
-- Проверка целостности данных
-- ============================================================
SELECT 'CATEGORIES' AS tbl, COUNT(*) AS cnt FROM CATEGORIES UNION ALL
SELECT 'GAMES', COUNT(*) FROM GAMES UNION ALL
SELECT 'GAME_CATEGORIES', COUNT(*) FROM GAME_CATEGORIES UNION ALL
SELECT 'MEMBERSHIP_PLANS', COUNT(*) FROM MEMBERSHIP_PLANS UNION ALL
SELECT 'MEMBERS', COUNT(*) FROM MEMBERS UNION ALL
SELECT 'MEMBER_ACCOUNTS', COUNT(*) FROM MEMBER_ACCOUNTS UNION ALL
SELECT 'STAFF', COUNT(*) FROM STAFF UNION ALL
SELECT 'ACCOUNTS', COUNT(*) FROM ACCOUNTS UNION ALL
SELECT 'SHELVES', COUNT(*) FROM SHELVES UNION ALL
SELECT 'COPIES', COUNT(*) FROM COPIES UNION ALL
SELECT 'RENTALS', COUNT(*) FROM RENTALS UNION ALL
SELECT 'TOURNAMENTS', COUNT(*) FROM TOURNAMENTS UNION ALL
SELECT 'TOURNAMENT_PARTICIPANTS', COUNT(*) FROM TOURNAMENT_PARTICIPANTS;
GO

-- ============================================================
-- Проверки согласованности (каждый запрос должен вернуть 0)
-- ============================================================
SELECT 'Копии без игры/полки (FK)'            AS проверка, COUNT(*) AS нарушений FROM COPIES c WHERE NOT EXISTS (SELECT 1 FROM GAMES g WHERE g.game_id = c.game_id) OR NOT EXISTS (SELECT 1 FROM SHELVES s WHERE s.shelf_id = c.shelf_id)
UNION ALL SELECT 'Буква шкафа не кириллица (А-Г)', COUNT(*) FROM SHELVES WHERE UNICODE(bookcase) NOT BETWEEN 1040 AND 1043
UNION ALL SELECT 'Аренда раньше reg_date участника', COUNT(*) FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id WHERE r.rental_date < m.reg_date
UNION ALL SELECT 'Турнир (прошедший) раньше reg_date', COUNT(*) FROM TOURNAMENT_PARTICIPANTS tp JOIN TOURNAMENTS t ON t.tournament_id = tp.tournament_id JOIN MEMBERS m ON m.member_id = tp.member_id WHERE t.event_date < m.reg_date AND t.event_date <= CAST(GETDATE() AS DATE)
UNION ALL SELECT 'is_on_shelf не совпадает с открытой арендой', COUNT(*) FROM COPIES c WHERE c.is_on_shelf <> CASE WHEN EXISTS (SELECT 1 FROM RENTALS r WHERE r.copy_id = c.copy_id AND r.return_date IS NULL) THEN 0 ELSE 1 END
UNION ALL SELECT 'Открытых аренд больше лимита тарифа', COUNT(*) FROM (SELECT r.member_id FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id WHERE r.return_date IS NULL GROUP BY r.member_id, p.max_active_rentals HAVING COUNT(*) > p.max_active_rentals) x
UNION ALL SELECT 'Участник с открытой арендой без активной подписки', COUNT(DISTINCT r.member_id) FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id LEFT JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id WHERE r.return_date IS NULL AND (p.plan_id IS NULL OR p.duration_days - DATEDIFF(DAY, m.reg_date, CAST(GETDATE() AS DATE)) <= 0)
UNION ALL SELECT 'id не начинаются с 1 / есть пропуски (GAMES, SHELVES, COPIES, MEMBERS, RENTALS, TOURNAMENTS)', (SELECT COUNT(*) FROM (SELECT 1 AS x FROM GAMES HAVING MIN(game_id) <> 1 OR MAX(game_id) <> COUNT(*) UNION ALL SELECT 1 FROM SHELVES HAVING MIN(shelf_id) <> 1 OR MAX(shelf_id) <> COUNT(*) UNION ALL SELECT 1 FROM COPIES HAVING MIN(copy_id) <> 1 OR MAX(copy_id) <> COUNT(*) UNION ALL SELECT 1 FROM MEMBERS HAVING MIN(member_id) <> 1 OR MAX(member_id) <> COUNT(*) UNION ALL SELECT 1 FROM RENTALS HAVING MIN(rental_id) <> 1 OR MAX(rental_id) <> COUNT(*) UNION ALL SELECT 1 FROM TOURNAMENTS HAVING MIN(tournament_id) <> 1 OR MAX(tournament_id) <> COUNT(*)) q)
UNION ALL SELECT 'Срок аренды (due_date - rental_date) больше max_days_for_rent тарифа', COUNT(*) FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id WHERE DATEDIFF(DAY, r.rental_date, r.due_date) > p.max_days_for_rent
UNION ALL SELECT 'Штраф не равен дни просрочки × fine_per_day тарифа', COUNT(*) FROM RENTALS r JOIN MEMBERS m ON m.member_id = r.member_id LEFT JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id WHERE r.fine_amount <> CASE WHEN r.return_date > r.due_date THEN DATEDIFF(DAY, r.due_date, r.return_date) * COALESCE(p.fine_per_day, 0) ELSE 0 END
UNION ALL SELECT 'Аренда раньше найма сотрудника', COUNT(*) FROM RENTALS r JOIN STAFF s ON s.staff_id = r.staff_id WHERE r.rental_date < s.hire_date;
GO

-- Статус подписок на сегодня (ожидаем ~70% active)
SELECT CASE WHEN p.plan_id IS NOT NULL AND p.duration_days - DATEDIFF(DAY, m.reg_date, CAST(GETDATE() AS DATE)) > 0 THEN 'active' ELSE 'expired' END AS статус,
       COUNT(*) AS участников
FROM MEMBERS m LEFT JOIN MEMBERSHIP_PLANS p ON p.plan_id = m.plan_id
GROUP BY CASE WHEN p.plan_id IS NOT NULL AND p.duration_days - DATEDIFF(DAY, m.reg_date, CAST(GETDATE() AS DATE)) > 0 THEN 'active' ELSE 'expired' END;
GO
