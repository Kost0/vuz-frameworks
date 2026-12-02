-- ============================================================
-- Трекер обучения: SQL-запросы проекта (ПР7)
-- ============================================================
-- Файл читает приложение (db/queries.py): запрос находится по имени
-- из строки «-- name: ...». Строки-комментарии при выполнении
-- отбрасываются, в SQLite уходит только текст запроса.
--
-- Проверка запроса в SQLite CLI (из корня проекта):
--     sqlite3 data/tracker.sqlite
--     sqlite> .parameter set ?1 1
--     sqlite> .parameter set ?2 2
--     sqlite> <текст запроса>
-- Знак ? – параметр запроса: в приложении значение передаётся
-- отдельно от текста SQL (conn.execute(sql, [значение])), а в CLI
-- задаётся командой .parameter set ?N значение (N – номер ?).
--
-- Таблицы: users, courses, themes, progress, completed_themes
-- (см. sql/schema.sql).
-- ============================================================


-- ============================================================
-- 1. Выборка списков (SELECT, ORDER BY, LIMIT)
-- ============================================================

-- name: students_list
-- Запрос 1. Список студентов, отсортированный по имени.
-- Страницы: вход (/login/), поиск курсов (/courses/available/).
SELECT id,
       name,
       email
FROM users
ORDER BY name;

-- name: courses_latest
-- Запрос 2. Последние добавленные курсы (ORDER BY + LIMIT).
-- Параметр ?1 – сколько курсов вывести (например, 3).
-- Страница: главная (/).
SELECT id,
       name
FROM courses
ORDER BY id DESC
LIMIT ?;


-- ============================================================
-- 2. Фильтрация (WHERE)
-- ============================================================

-- name: user_by_id
-- Запрос 3. Студент по идентификатору (WHERE по первичному ключу).
-- Параметр ?1 – users.id (например, 1).
-- Используется на каждой странице, чтобы показать вошедшего студента.
SELECT id,
       name,
       email
FROM users
WHERE id = ?;

-- name: course_by_id
-- Запрос 4. Курс по идентификатору.
-- Параметр ?1 – courses.id (например, 1).
-- Страницы: курс и тема. Пустой результат – курс не найден (404).
SELECT id,
       name
FROM courses
WHERE id = ?;

-- name: theme_in_course
-- Запрос 5. Тема курса по номеру внутри курса (два условия WHERE).
-- Параметры: ?1 – courses.id (1), ?2 – themes.number (2).
-- Страница: тема курса.
SELECT id,
       number,
       name,
       content
FROM themes
WHERE course_id = ?
  AND number = ?;

-- name: progress_for_user_course
-- Запрос 6. Прогресс конкретного студента по конкретному курсу.
-- Параметры: ?1 – users.id (1), ?2 – courses.id (1).
-- Пустой результат – студент ещё не начинал курс.
SELECT id
FROM progress
WHERE user_id = ?
  AND course_id = ?;


-- ============================================================
-- 3. Соединение таблиц (JOIN)
-- ============================================================

-- name: theme_completed_by
-- Запрос 7. Кто прошёл тему: соединение трёх таблиц.
-- Параметр ?1 – themes.id (глобальный идентификатор темы, 1).
-- Страница: тема курса («Прошли тему»).
SELECT users.id AS user_id,
       users.name AS user_name,
       completed_themes.completed_at
FROM completed_themes
JOIN progress ON progress.id = completed_themes.progress_id
JOIN users ON users.id = progress.user_id
WHERE completed_themes.theme_id = ?
ORDER BY progress.id;

-- name: theme_statuses
-- Запрос 8. Темы курса со статусом «пройдена» (LEFT JOIN + CASE).
-- Параметры: ?1 – progress.id или NULL, ?2 – courses.id (1).
-- LEFT JOIN оставляет в результате и непройденные темы: для них
-- completed_themes.theme_id равен NULL, и статус будет 0.
-- Если ?1 = NULL (у студента нет прогресса), все темы «не пройдены».
-- Страницы: курс, карточка прогресса.
SELECT themes.id,
       themes.number,
       themes.name,
       CASE
           WHEN completed_themes.theme_id IS NULL THEN 0
           ELSE 1
       END AS completed
FROM themes
LEFT JOIN completed_themes
       ON completed_themes.theme_id = themes.id
      AND completed_themes.progress_id = ?
WHERE themes.course_id = ?
ORDER BY themes.number;

-- name: progress_list
-- Запрос 9. Полная информация о прогрессе: студент, курс, процент
-- (JOIN нескольких таблиц + COUNT + GROUP BY).
-- Вместо идентификаторов запрос возвращает готовые для страницы
-- данные: имя студента, название курса, число пройденных тем и
-- процент. COALESCE подставляет 0, если в курсе нет тем.
-- Страница: список прогресса (/progress/).
SELECT progress.id,
       users.id AS user_id,
       users.name AS user_name,
       users.email,
       courses.id AS course_id,
       courses.name AS course_name,
       COUNT(themes.id) AS themes_count,
       COUNT(completed_themes.theme_id) AS completed_count,
       COALESCE(
           ROUND(
               100.0 * COUNT(completed_themes.theme_id)
               / NULLIF(COUNT(themes.id), 0)
           ),
           0
       ) AS percent
FROM progress
JOIN users ON users.id = progress.user_id
JOIN courses ON courses.id = progress.course_id
LEFT JOIN themes ON themes.course_id = courses.id
LEFT JOIN completed_themes
       ON completed_themes.progress_id = progress.id
      AND completed_themes.theme_id = themes.id
GROUP BY progress.id,
         users.id,
         users.name,
         users.email,
         courses.id,
         courses.name
ORDER BY progress.id;

-- name: progress_by_id
-- Запрос 10. Карточка одного прогресса (тот же JOIN + WHERE).
-- Параметр ?1 – progress.id (1).
-- Страница: /progress/<id>/. Пустой результат – 404.
SELECT progress.id,
       users.id AS user_id,
       users.name AS user_name,
       users.email,
       courses.id AS course_id,
       courses.name AS course_name,
       COUNT(themes.id) AS themes_count,
       COUNT(completed_themes.theme_id) AS completed_count,
       COALESCE(
           ROUND(
               100.0 * COUNT(completed_themes.theme_id)
               / NULLIF(COUNT(themes.id), 0)
           ),
           0
       ) AS percent
FROM progress
JOIN users ON users.id = progress.user_id
JOIN courses ON courses.id = progress.course_id
LEFT JOIN themes ON themes.course_id = courses.id
LEFT JOIN completed_themes
       ON completed_themes.progress_id = progress.id
      AND completed_themes.theme_id = themes.id
WHERE progress.id = ?
GROUP BY progress.id,
         users.id,
         users.name,
         users.email,
         courses.id,
         courses.name;

-- name: student_progress
-- Запрос 11. Курсы студента и процент прохождения (JOIN + WHERE).
-- Параметр ?1 – users.id (1).
-- Страница: «Мои курсы» (/my/), блок «В процессе».
SELECT progress.id,
       courses.id AS course_id,
       courses.name AS course_name,
       COUNT(themes.id) AS themes_count,
       COUNT(completed_themes.theme_id) AS completed_count,
       COALESCE(
           ROUND(
               100.0 * COUNT(completed_themes.theme_id)
               / NULLIF(COUNT(themes.id), 0)
           ),
           0
       ) AS percent
FROM progress
JOIN courses ON courses.id = progress.course_id
LEFT JOIN themes ON themes.course_id = courses.id
LEFT JOIN completed_themes
       ON completed_themes.progress_id = progress.id
      AND completed_themes.theme_id = themes.id
WHERE progress.user_id = ?
GROUP BY progress.id,
         courses.id,
         courses.name
ORDER BY courses.id;

-- name: courses_overview
-- Запрос 12. Курсы с числом тем и числом студентов
-- (два LEFT JOIN + COUNT(DISTINCT) + GROUP BY).
-- LEFT JOIN сохраняет курсы без тем или без студентов (будет 0).
-- DISTINCT нужен, потому что после двух соединений строки курса
-- повторяются: темы × прогресс.
-- Страница: список курсов (/courses/).
SELECT courses.id,
       courses.name,
       COUNT(DISTINCT themes.id) AS themes_count,
       COUNT(DISTINCT progress.id) AS students_count
FROM courses
LEFT JOIN themes ON themes.course_id = courses.id
LEFT JOIN progress ON progress.course_id = courses.id
GROUP BY courses.id,
         courses.name
ORDER BY courses.id;


-- ============================================================
-- 4. Подзапрос, несколько условий, фильтрация групп
-- ============================================================

-- name: courses_not_started
-- Запрос 13. Курсы, которые студент ещё не начал, с минимальным
-- числом тем (подзапрос NOT IN + GROUP BY + HAVING).
-- Параметры: ?1 – users.id (1), ?2 – минимальное число тем (0).
-- Внутренний запрос получает курсы, по которым у студента уже есть
-- прогресс; внешний исключает их из списка (NOT IN). WHERE отбирает
-- отдельные записи до группировки, HAVING – группы после неё.
-- Страницы: поиск курсов (/courses/available/), «Мои курсы».
SELECT courses.id,
       courses.name,
       COUNT(themes.id) AS themes_count
FROM courses
LEFT JOIN themes ON themes.course_id = courses.id
WHERE courses.id NOT IN (
    SELECT progress.course_id
    FROM progress
    WHERE progress.user_id = ?
)
GROUP BY courses.id,
         courses.name
HAVING COUNT(themes.id) >= ?
ORDER BY courses.id;

-- name: popular_courses
-- Запрос 14. Популярные курсы: у которых не меньше N студентов
-- (JOIN + GROUP BY + HAVING).
-- Параметр ?1 – минимальное число студентов (2).
-- Условие HAVING применяется к группам: считается число прогрессов
-- по каждому курсу, и затем отбираются подходящие группы.
-- Страница: статистика (/progress/statistics/).
SELECT courses.id,
       courses.name AS course_name,
       COUNT(progress.id) AS students_count
FROM courses
JOIN progress ON progress.course_id = courses.id
GROUP BY courses.id,
         courses.name
HAVING COUNT(progress.id) >= ?
ORDER BY students_count DESC,
         courses.name;


-- ============================================================
-- 5. Агрегатные функции (COUNT, MIN, MAX, AVG, SUM)
-- ============================================================

-- name: totals_counts
-- Запрос 15. Общее количество курсов, тем, студентов и прогрессов
-- (COUNT(*) в подзапросах, одна строка результата).
-- Страницы: главная, статистика.
SELECT (SELECT COUNT(*) FROM courses) AS courses_count,
       (SELECT COUNT(*) FROM themes) AS themes_count,
       (SELECT COUNT(*) FROM users) AS students_count,
       (SELECT COUNT(*) FROM progress) AS progress_count;

-- name: marks_summary
-- Запрос 16. Сколько тем отмечено пройденными и у скольких из них
-- известна дата (COUNT(*) и COUNT(столбец)).
-- COUNT(*) считает все строки, COUNT(completed_at) – только строки,
-- где значение не NULL. Для данных из JSON дата неизвестна (NULL).
-- Страница: статистика.
SELECT COUNT(*) AS marks_total,
       COUNT(completed_at) AS marks_dated,
       COUNT(*) - COUNT(completed_at) AS marks_undated
FROM completed_themes;

-- name: themes_stats
-- Запрос 17. Сколько тем в курсах: минимум, максимум, среднее и
-- сумма (MIN, MAX, AVG, SUM по результату вложенного запроса).
-- Страница: статистика.
SELECT MIN(themes_count) AS min_themes,
       MAX(themes_count) AS max_themes,
       AVG(themes_count) AS avg_themes,
       SUM(themes_count) AS total_themes
FROM (
    SELECT COUNT(themes.id) AS themes_count
    FROM courses
    LEFT JOIN themes ON themes.course_id = courses.id
    GROUP BY courses.id
);


-- ============================================================
-- 6. Группировка (GROUP BY)
-- ============================================================

-- name: course_students_stats
-- Запрос 18. По каждому курсу: сколько студентов его проходят и
-- сколько тем отмечено пройденными (LEFT JOIN + GROUP BY).
-- Курс без студентов остаётся в результате со значениями 0.
-- Страница: статистика.
SELECT courses.id,
       courses.name AS course_name,
       COUNT(DISTINCT progress.id) AS students_count,
       COUNT(completed_themes.theme_id) AS marks_count
FROM courses
LEFT JOIN progress ON progress.course_id = courses.id
LEFT JOIN completed_themes ON completed_themes.progress_id = progress.id
GROUP BY courses.id,
         courses.name
ORDER BY students_count DESC,
         courses.name;

-- name: student_activity_stats
-- Запрос 19. По каждому студенту: сколько курсов он проходит и
-- сколько тем отметил пройденными (LEFT JOIN + GROUP BY).
-- Страница: статистика.
SELECT users.id,
       users.name AS user_name,
       COUNT(DISTINCT progress.id) AS courses_count,
       COUNT(completed_themes.theme_id) AS marks_count
FROM users
LEFT JOIN progress ON progress.user_id = users.id
LEFT JOIN completed_themes ON completed_themes.progress_id = progress.id
GROUP BY users.id,
         users.name
ORDER BY marks_count DESC,
         users.name;


-- ============================================================
-- 7. Изменение данных (INSERT)
-- ============================================================

-- name: progress_ensure
-- Запрос 20. Создать запись прогресса студента по курсу, если её
-- ещё нет. Параметры: ?1 – users.id, ?2 – courses.id.
-- Пара (user_id, course_id) уникальна, поэтому INSERT OR IGNORE
-- при повторном вызове ничего не добавляет и не вызывает ошибку.
INSERT OR IGNORE INTO progress (user_id, course_id)
VALUES (?, ?);

-- name: theme_mark_completed
-- Запрос 21. Отметить тему пройденной.
-- Параметры: ?1 – progress.id, ?2 – themes.id, ?3 – дата YYYY-MM-DD.
-- Первичный ключ (progress_id, theme_id) не позволяет добавить одну
-- тему дважды, поэтому повторная отметка безопасна.
INSERT OR IGNORE INTO completed_themes (progress_id, theme_id, completed_at)
VALUES (?, ?, ?);


-- ============================================================
-- 8. Служебный запрос
-- ============================================================

-- name: table_counts
-- Запрос 22. Количество записей в каждой таблице: проверка импорта
-- данных из JSON (UNION ALL объединяет результаты запросов).
SELECT 'users' AS table_name,
       COUNT(*) AS rows_count
FROM users
UNION ALL
SELECT 'courses',
       COUNT(*)
FROM courses
UNION ALL
SELECT 'themes',
       COUNT(*)
FROM themes
UNION ALL
SELECT 'progress',
       COUNT(*)
FROM progress
UNION ALL
SELECT 'completed_themes',
       COUNT(*)
FROM completed_themes;
