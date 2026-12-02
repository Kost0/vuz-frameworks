-- ============================================================
-- Трекер обучения: структура базы данных SQLite (ПР7)
-- ============================================================
-- Файл можно выполнять повторно: IF NOT EXISTS создаёт таблицу
-- только в том случае, если её ещё нет.
--
-- Порядок таблиц важен: сначала создаются таблицы, на которые
-- ссылаются внешние ключи (users, courses), затем зависимые.

-- Студенты (сущность User из ПР3).
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE
);

-- Учебные курсы (сущность Course).
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

-- Темы курсов (сущность Theme).
-- В JSON номер темы уникален только внутри курса, поэтому у темы
-- есть собственный первичный ключ id, а исходный номер хранится
-- в поле number (именно он используется в адресах страниц).
CREATE TABLE IF NOT EXISTS themes (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    UNIQUE (course_id, number),
    FOREIGN KEY (course_id) REFERENCES courses(id)
);

-- Прогресс студента по курсу (сущность Progress).
-- Один студент проходит курс один раз: пара (user_id, course_id)
-- уникальна.
CREATE TABLE IF NOT EXISTS progress (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    UNIQUE (user_id, course_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (course_id) REFERENCES courses(id)
);

-- Пройденные темы. В JSON это список completed_theme_ids внутри
-- записи прогресса; в реляционной модели список выносится в
-- отдельную таблицу связи «прогресс – тема».
-- completed_at – дата отметки (YYYY-MM-DD). Поле допускает NULL:
-- для данных, перенесённых из JSON, дата прохождения неизвестна.
CREATE TABLE IF NOT EXISTS completed_themes (
    progress_id INTEGER NOT NULL,
    theme_id INTEGER NOT NULL,
    completed_at TEXT,
    PRIMARY KEY (progress_id, theme_id),
    FOREIGN KEY (progress_id) REFERENCES progress(id),
    FOREIGN KEY (theme_id) REFERENCES themes(id)
);
