-- ============================================================
-- Клуб настольных игр — создание базы данных и таблиц (Версия 3)
-- СУБД: Microsoft SQL Server (T-SQL)
-- ============================================================

CREATE DATABASE BoardGameClub;
GO

USE BoardGameClub;
GO

-- ---------- 1. GAMES (Каталог игр) ----------
CREATE TABLE GAMES (
    game_id           INT IDENTITY(1,1) PRIMARY KEY,
    title             NVARCHAR(150)   NOT NULL,
    publisher         NVARCHAR(100)   NULL,
    min_players       TINYINT         NOT NULL,
    max_players       TINYINT         NOT NULL,
    avg_duration_min  SMALLINT        NULL,
    complexity        TINYINT         NOT NULL,
    CONSTRAINT CK_GAMES_players   CHECK (min_players <= max_players AND min_players > 0),
    CONSTRAINT CK_GAMES_complex   CHECK (complexity BETWEEN 1 AND 5)
);
GO

-- ---------- 2. CATEGORIES (Категории игр) ----------
CREATE TABLE CATEGORIES (
    category_id  INT IDENTITY(1,1) PRIMARY KEY,
    name         NVARCHAR(60) NOT NULL UNIQUE
);
GO

-- ---------- 3. GAME_CATEGORIES (Связь игр и категорий, M:M) ----------
CREATE TABLE GAME_CATEGORIES (
    game_id      INT NOT NULL,
    category_id  INT NOT NULL,
    CONSTRAINT PK_GAME_CATEGORIES PRIMARY KEY (game_id, category_id),
    CONSTRAINT FK_GC_GAME     FOREIGN KEY (game_id)     REFERENCES GAMES(game_id),
    CONSTRAINT FK_GC_CATEGORY FOREIGN KEY (category_id) REFERENCES CATEGORIES(category_id)
);
GO

-- ---------- 4. MEMBERSHIP_PLANS (Тарифные планы) ----------
CREATE TABLE MEMBERSHIP_PLANS (
    plan_id             INT IDENTITY(1,1) PRIMARY KEY,
    name                NVARCHAR(60)   NOT NULL,
    price               DECIMAL(10,2)  NOT NULL,
    max_active_rentals  TINYINT        NOT NULL,
    duration_days       SMALLINT       NOT NULL,
    max_days_for_rent   SMALLINT       NOT NULL,   -- максимальный срок одной аренды, дней
    fine_per_day        DECIMAL(10,2)  NOT NULL DEFAULT 0,   -- ставка штрафа за день просрочки, руб.
    CONSTRAINT CK_PLAN_price CHECK (price >= 0),
    CONSTRAINT CK_PLAN_limit CHECK (max_active_rentals > 0),
    CONSTRAINT CK_PLAN_days  CHECK (duration_days > 0),
    CONSTRAINT CK_PLAN_rent  CHECK (max_days_for_rent > 0 AND max_days_for_rent <= duration_days),
    CONSTRAINT CK_PLAN_fine  CHECK (fine_per_day >= 0)
);
GO

-- ---------- 5. MEMBERS (Участники клуба) ----------
CREATE TABLE MEMBERS (
    member_id   INT IDENTITY(1,1) PRIMARY KEY,
    plan_id     INT NULL,
    full_name   NVARCHAR(150) NOT NULL,
    phone       VARCHAR(20)   NULL,
    email       VARCHAR(100)  NULL UNIQUE,
    reg_date    DATE NOT NULL DEFAULT CAST(GETDATE() AS DATE),
    CONSTRAINT FK_MEMBERS_PLAN FOREIGN KEY (plan_id) REFERENCES MEMBERSHIP_PLANS(plan_id)
);
GO

-- ---------- 6. MEMBER_ACCOUNTS (Аккаунты участников, 1:1 с MEMBERS) ----------
CREATE TABLE MEMBER_ACCOUNTS (
    member_account_id INT IDENTITY(1,1) PRIMARY KEY,
    member_id         INT NOT NULL UNIQUE,
    login             VARCHAR(50)  NOT NULL UNIQUE,
    password_hash     VARCHAR(255) NOT NULL,
    CONSTRAINT FK_MEMBER_ACCOUNTS_MEMBER FOREIGN KEY (member_id) REFERENCES MEMBERS(member_id)
);
GO

-- ---------- 7. STAFF (Персонал клуба) ----------
CREATE TABLE STAFF (
    staff_id    INT IDENTITY(1,1) PRIMARY KEY,
    full_name   NVARCHAR(150) NOT NULL,
    position    NVARCHAR(60)  NOT NULL,
    hire_date   DATE NOT NULL
);
GO

-- ---------- 8. ACCOUNTS (Учётные записи персонала, 1:1 с STAFF) ----------
CREATE TABLE ACCOUNTS (
    account_id     INT IDENTITY(1,1) PRIMARY KEY,
    staff_id       INT NOT NULL UNIQUE,
    login          VARCHAR(50)  NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    role           VARCHAR(30)  NOT NULL,
    CONSTRAINT FK_ACCOUNTS_STAFF FOREIGN KEY (staff_id) REFERENCES STAFF(staff_id),
    CONSTRAINT CK_ACCOUNTS_role  CHECK (role IN ('director', 'manager', 'manager_games', 'manager_tournaments', 'intern'))
);
GO

-- ---------- 9. SHELVES (Полки стеллажей) ----------
-- Шкаф: одна буква (А, Б, В...), Полка: число от 1 до 4 (снизу вверх), Ряд: число от 1 до 8.
CREATE TABLE SHELVES (
    shelf_id      INT IDENTITY(1,1) PRIMARY KEY,
    bookcase      NCHAR(1)    NOT NULL,   -- буква шкафа: А, Б, В...
    shelf_number  TINYINT     NOT NULL,   -- номер полки (максимум 4)
    row_number    TINYINT     NOT NULL,   -- номер ряда на полке (максимум 8)
    CONSTRAINT UQ_SHELVES_position UNIQUE (bookcase, shelf_number, row_number),
    CONSTRAINT CK_SHELVES_shelf    CHECK (shelf_number BETWEEN 1 AND 4),
    CONSTRAINT CK_SHELVES_row      CHECK (row_number BETWEEN 1 AND 8)
);
GO

-- ---------- 10. COPIES (Экземпляры игр) ----------
CREATE TABLE COPIES (
    copy_id          INT IDENTITY(1,1) PRIMARY KEY,
    game_id          INT NOT NULL,
    shelf_id         INT NOT NULL,
    condition_status VARCHAR(20) NOT NULL,
    purchase_date    DATE NOT NULL,
    is_on_shelf      BIT NOT NULL DEFAULT 1,   -- 1 = на полке, 0 = выдан
    CONSTRAINT FK_COPIES_GAME  FOREIGN KEY (game_id)  REFERENCES GAMES(game_id),
    CONSTRAINT FK_COPIES_SHELF FOREIGN KEY (shelf_id) REFERENCES SHELVES(shelf_id),
    CONSTRAINT CK_COPIES_cond  CHECK (condition_status IN ('new','good','worn','damaged')),
    CONSTRAINT CK_COPIES_date  CHECK (purchase_date <= CAST(GETDATE() AS DATE))
);
GO

-- ---------- 11. RENTALS (Аренда экземпляров) ----------
CREATE TABLE RENTALS (
    rental_id    INT IDENTITY(1,1) PRIMARY KEY,
    copy_id      INT NOT NULL,
    member_id    INT NOT NULL,
    staff_id     INT NOT NULL,
    rental_date  DATE NOT NULL DEFAULT CAST(GETDATE() AS DATE),
    due_date     DATE NOT NULL,
    return_date  DATE NULL,
    fine_amount  DECIMAL(10,2) NOT NULL DEFAULT 0,
    CONSTRAINT FK_RENTALS_COPY   FOREIGN KEY (copy_id)   REFERENCES COPIES(copy_id),
    CONSTRAINT FK_RENTALS_MEMBER FOREIGN KEY (member_id) REFERENCES MEMBERS(member_id),
    CONSTRAINT FK_RENTALS_STAFF  FOREIGN KEY (staff_id)  REFERENCES STAFF(staff_id),
    CONSTRAINT CK_RENTALS_dates  CHECK (due_date >= rental_date AND (return_date IS NULL OR return_date >= rental_date)),
    CONSTRAINT CK_RENTALS_fine   CHECK (fine_amount >= 0)
);
GO

-- ---------- 12. TOURNAMENTS (Турниры) ----------
CREATE TABLE TOURNAMENTS (
    tournament_id     INT IDENTITY(1,1) PRIMARY KEY,
    game_id           INT NOT NULL,
    event_date        DATE NOT NULL,
    location          NVARCHAR(150) NULL,
    max_participants  SMALLINT NOT NULL,
    CONSTRAINT FK_TOURN_GAME FOREIGN KEY (game_id) REFERENCES GAMES(game_id),
    CONSTRAINT CK_TOURN_max  CHECK (max_participants > 0)
);
GO

-- ---------- 13. TOURNAMENT_PARTICIPANTS (Участники турниров, M:M) ----------
CREATE TABLE TOURNAMENT_PARTICIPANTS (
    tournament_id  INT NOT NULL,
    member_id      INT NOT NULL,
    place          SMALLINT NULL,
    CONSTRAINT PK_TP PRIMARY KEY (tournament_id, member_id),
    CONSTRAINT FK_TP_TOURNAMENT FOREIGN KEY (tournament_id) REFERENCES TOURNAMENTS(tournament_id),
    CONSTRAINT FK_TP_MEMBER     FOREIGN KEY (member_id)     REFERENCES MEMBERS(member_id)
);
GO

-- ============================================================
-- Индексы на внешних ключах для оптимизации запросов
-- ============================================================
CREATE INDEX IX_COPIES_game             ON COPIES(game_id);
CREATE INDEX IX_COPIES_shelf            ON COPIES(shelf_id);
CREATE INDEX IX_RENTALS_copy            ON RENTALS(copy_id);
CREATE INDEX IX_RENTALS_member          ON RENTALS(member_id);
CREATE INDEX IX_RENTALS_staff           ON RENTALS(staff_id);
CREATE INDEX IX_TOURN_game              ON TOURNAMENTS(game_id);
CREATE INDEX IX_MEMBERS_plan            ON MEMBERS(plan_id);
CREATE INDEX IX_MEMBER_ACCOUNTS_member  ON MEMBER_ACCOUNTS(member_id);
GO
