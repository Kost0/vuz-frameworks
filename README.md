# vuz-frameworks – трекер прогресса обучения

## 1. Назначение

Приложение для планирования обучения и отслеживания прогресса по курсам и
темам. Консольная версия (ПР3) дополнена веб-интерфейсом на Django (ПР5),
в ПР6 веб-интерфейс переведён на шаблоны Django, а в ПР7 данные веб-части
перенесены из JSON-файлов в реляционную базу данных SQLite.

Возможности:

* просмотр списка курсов и информации о конкретном курсе в браузере;
* вход за конкретного студента по имени (без пароля) и страница «Мои курсы»
  с личным прогрессом;
* просмотр темы курса с текстом и списка пользователей, прошедших тему;
* отметка темы пройденной вошедшим студентом (сохраняется в базе SQLite);
* просмотр прогресса пользователей по курсам и детальной карточки прогресса;
* поиск курсов, которые студент ещё не начал (ПР7);
* статистика: общие показатели, студенты и курсы, популярные курсы (ПР7);
* (консоль) добавление курса, отметка темы пройденной, поиск курсов,
  фильтрация и сортировка по прогрессу – работает с JSON-файлами.

## 2. Используемые технологии

* Python 3.10+;
* Django 5.2 – веб-фреймворк;
* Django Template Language (DTL) – шаблоны страниц;
* SQLite и стандартная библиотека `sqlite3` – база данных и работа с ней
  из Python (Django ORM пока не используется);
* SQL – схема и запросы в каталоге `sql/`;
* HTML5, CSS3, Bootstrap 5.3 (через CDN), JavaScript – интерфейс;
* JSON – исходные данные проекта и данные консольной версии;
* pytest и pytest-django – автоматизированные тесты;
* flake8, autopep8, pyright (движок Pylance) – проверка качества кода;
* Git.

## 3. Предметная область

Основные сущности:

* `User` – пользователь системы (студент);
* `Course` – учебный курс;
* `Theme` – тема курса;
* `Progress` – прогресс конкретного пользователя по конкретному курсу.

Связи между объектами:

```text
User
 └── Progress
      ├── User → пользователь
      └── Course → курс
                    └── Theme[] → темы курса
```

Один пользователь может изучать несколько курсов, поэтому у него может быть
несколько объектов `Progress`.

### Классы предметной области (ПР3)

Классы `User`, `Course`, `Theme`, `Progress` из каталога `models/` остаются
основой консольной версии и JSON-хранилища:

* `User` – `id`, `name`, `email`, `progresses`; методы `add_progress()`,
  `get_progress()`, `from_data()`, `to_data()`;
* `Course` – `id`, `name`, `themes`; методы `add_theme()`, `get_theme()`,
  `get_theme_by_id()`, `calculate_progress()`, `from_data()`, `to_data()`;
* `Theme` – `id`, `name`, `content`; методы `from_data()`, `to_data()`;
* `Progress` – `id`, `user`, `course`, `completed_theme_ids`; методы
  `mark_theme_completed()`, `is_theme_completed()`, `calculate_percent()`,
  `to_data()`.

Веб-часть после ПР7 эти классы не использует: страницы получают данные
прямо из SQLite, а процент прохождения считает SQL-запрос.

## 4. База данных SQLite (ПР7)

### 4.1. Схема данных

Каждой сущности предметной области соответствует таблица. Файл базы –
`data/tracker.sqlite`, команды создания таблиц – `sql/schema.sql`.

Таблица `users` (студенты):

| Поле | Тип | Назначение |
|---|---|---|
| `id` | INTEGER, PRIMARY KEY | идентификатор студента |
| `name` | TEXT, NOT NULL, UNIQUE | имя (по нему выполняется вход) |
| `email` | TEXT, NOT NULL, UNIQUE | электронная почта |

Таблица `courses` (курсы):

| Поле | Тип | Назначение |
|---|---|---|
| `id` | INTEGER, PRIMARY KEY | идентификатор курса |
| `name` | TEXT, NOT NULL | название курса |

Таблица `themes` (темы курсов):

| Поле | Тип | Назначение |
|---|---|---|
| `id` | INTEGER, PRIMARY KEY | идентификатор темы в базе |
| `course_id` | INTEGER, NOT NULL, FOREIGN KEY → `courses.id` | курс темы |
| `number` | INTEGER, NOT NULL | номер темы внутри курса (используется в адресах) |
| `name` | TEXT, NOT NULL | название темы |
| `content` | TEXT, NOT NULL, DEFAULT '' | текст темы |

Пара `(course_id, number)` уникальна. В JSON номер темы уникален только
внутри курса, поэтому у темы есть собственный ключ `id`, а исходный номер
хранится в `number`.

Таблица `progress` (прогресс студента по курсу):

| Поле | Тип | Назначение |
|---|---|---|
| `id` | INTEGER, PRIMARY KEY | идентификатор записи прогресса |
| `user_id` | INTEGER, NOT NULL, FOREIGN KEY → `users.id` | студент |
| `course_id` | INTEGER, NOT NULL, FOREIGN KEY → `courses.id` | курс |

Пара `(user_id, course_id)` уникальна: студент проходит курс один раз.

Таблица `completed_themes` (пройденные темы):

| Поле | Тип | Назначение |
|---|---|---|
| `progress_id` | INTEGER, NOT NULL, FOREIGN KEY → `progress.id` | чей прогресс |
| `theme_id` | INTEGER, NOT NULL, FOREIGN KEY → `themes.id` | какая тема пройдена |
| `completed_at` | TEXT, допускает NULL | дата отметки `YYYY-MM-DD` |

Первичный ключ – пара `(progress_id, theme_id)`: одну тему нельзя отметить
дважды. Список `completed_theme_ids` из JSON в реляционной модели вынесен в
отдельную таблицу связи.

Поле `completed_at` – единственное, где допустимо отсутствие значения:
для данных, перенесённых из JSON, дата прохождения неизвестна (`NULL`),
а темы, отмеченные в вебе, получают дату отметки.

### 4.2. Первичные и внешние ключи

```text
themes.course_id            → courses.id
progress.user_id            → users.id
progress.course_id          → courses.id
completed_themes.progress_id → progress.id
completed_themes.theme_id    → themes.id
```

```text
users ──< progress >── courses ──< themes
              │                       │
              └──< completed_themes >─┘
```

Проверка внешних ключей в SQLite по умолчанию выключена, поэтому
`get_connection()` при каждом подключении выполняет
`PRAGMA foreign_keys = ON`. Запись со ссылкой на несуществующую строку
отклоняется ошибкой `sqlite3.IntegrityError`.

### 4.3. Файлы и модули слоя базы данных

| Файл | Назначение |
|---|---|
| `sql/schema.sql` | команды `CREATE TABLE IF NOT EXISTS` (можно выполнять повторно) |
| `sql/queries.sql` | 22 проверенных SQL-запроса проекта с комментариями |
| `db/database.py` | `get_connection()`, `connect()`, `create_schema()`; `python -m db.database` показывает базу и число записей |
| `db/import_json.py` | перенос данных из JSON в SQLite с проверкой полноты |
| `db/queries.py` | загрузка запросов из `queries.sql` по имени, `fetch_all()`, `fetch_one()`, отметка темы пройденной |
| `data/tracker.sqlite` | файл базы данных |

`get_connection()` настраивает соединение: включает проверку внешних
ключей и устанавливает `conn.row_factory = sqlite3.Row`. Благодаря этому к
полям результата обращаются по именам: `row["name"]` в Python и
`{{ row.name }}` в шаблоне, а не по номеру столбца. Шаблон не зависит от
порядка полей в запросе.

### 4.4. Создание базы и перенос данных из JSON

Команды для PowerShell из корня проекта:

```text
python -m db.import_json
python -m db.database
```

Первая команда создаёт файл базы, выполняет `sql/schema.sql` и переносит
данные из `data/users.json`, `data/courses.json`, `data/progress.json`.
Вторая показывает путь к файлу, состояние проверки внешних ключей и число
записей в таблицах. Для текущих данных: `users` – 2, `courses` – 2,
`themes` – 9, `progress` – 3, `completed_themes` – 6.

Как преобразуются данные: словарь курсов с вложенными списками тем
превращается в строки таблиц `courses` и `themes` (у темы появляется
`course_id`); список `completed_theme_ids` превращается в строки
`completed_themes`, а номер темы в курсе заменяется глобальным
`themes.id` подзапросом по паре `(course_id, number)`.

Порядок импорта важен из-за внешних ключей: сначала `users` и `courses`,
затем `themes` и `progress`, в конце `completed_themes`. Иначе SQLite
отклонит запись, которая ссылается на ещё не существующую строку.

Проверка полноты: после импорта скрипт сравнивает число записей в каждой
таблице с содержимым JSON (`verify_import()`). Если записей меньше или
больше, импорт отменяется (`rollback`) с сообщением о том, в какой
таблице расхождение. Ссылка на несуществующую тему в `progress.json` тоже
останавливает импорт.

Повторный запуск:

* схема безопасна для повторного выполнения благодаря `IF NOT EXISTS`;
* если база уже содержит данные, `python -m db.import_json` отказывается
  их перезаписывать и сообщает об этом;
* `python -m db.import_json --reset` заменяет данные в базе данными из JSON
  (отметки, сделанные в вебе, при этом удаляются).

Создать базу вручную (как в методичке): `python -c "import sqlite3;
sqlite3.connect('data/tracker.sqlite').close()"`, затем выполнить схему
через `executescript()`; скрипт `db.import_json` делает всё это сам.

### 4.5. SQL-запросы проекта

Все запросы лежат в `sql/queries.sql`. Перед каждым запросом стоит строка
`-- name: имя` и комментарий с назначением; приложение загружает запросы из
этого файла по имени (`db/queries.py`), поэтому текст SQL существует в
одном месте и не расходится с проверенным в SQLite CLI.

Проверка запроса в SQLite CLI (из корня проекта):

```text
sqlite3 data/tracker.sqlite
sqlite> .parameter set ?1 1
sqlite> SELECT id, name FROM courses WHERE id = ?;
```

| № | Имя запроса | Вид | Что делает | Страница |
|---|---|---|---|---|
| 1 | `students_list` | SELECT | список студентов | вход, поиск курсов |
| 2 | `courses_latest` | SELECT, ORDER BY, LIMIT | последние курсы | главная |
| 3 | `user_by_id` | WHERE | студент по id | все страницы (меню) |
| 4 | `course_by_id` | WHERE | курс по id | курс, тема |
| 5 | `theme_in_course` | WHERE (два условия) | тема по курсу и номеру | тема |
| 6 | `progress_for_user_course` | WHERE (два условия) | прогресс студента по курсу | отметка темы |
| 7 | `theme_completed_by` | JOIN трёх таблиц | кто прошёл тему | тема |
| 8 | `theme_statuses` | LEFT JOIN, CASE | темы курса со статусом | курс, карточка прогресса |
| 9 | `progress_list` | JOIN, COUNT, GROUP BY | студент, курс и процент | список прогресса |
| 10 | `progress_by_id` | JOIN, COUNT, GROUP BY, WHERE | карточка прогресса | карточка прогресса |
| 11 | `student_progress` | JOIN, COUNT, GROUP BY, WHERE | курсы студента и процент | «Мои курсы» |
| 12 | `courses_overview` | LEFT JOIN, COUNT(DISTINCT), GROUP BY | курсы с числом тем и студентов | список курсов |
| 13 | `courses_not_started` | NOT IN, GROUP BY, HAVING | курсы, которые студент не начал | поиск курсов, «Мои курсы» |
| 14 | `popular_courses` | JOIN, GROUP BY, HAVING | курсы с числом студентов не меньше N | статистика |
| 15 | `totals_counts` | COUNT | общее число курсов, тем, студентов | главная, статистика |
| 16 | `marks_summary` | COUNT(*), COUNT(столбец) | отметки и отметки с датой | статистика |
| 17 | `themes_stats` | MIN, MAX, AVG, SUM | число тем в курсах | статистика |
| 18 | `course_students_stats` | LEFT JOIN, GROUP BY | студенты и отметки по курсам | статистика |
| 19 | `student_activity_stats` | LEFT JOIN, GROUP BY | курсы и отметки по студентам | статистика |
| 20 | `progress_ensure` | INSERT OR IGNORE | создать прогресс | отметка темы |
| 21 | `theme_mark_completed` | INSERT OR IGNORE | отметить тему | отметка темы |
| 22 | `table_counts` | COUNT, UNION ALL | записи в таблицах | импорт, `db.database` |

Запросов каждого вида не менее двух: выборка списков (1, 2, 15, 16),
фильтрация `WHERE` (3–6), соединение `JOIN` (7–12, 14), агрегатные функции
(9–12, 15–19), группировка `GROUP BY` (9–14, 18, 19), фильтрация групп
`HAVING` (13, 14).

Различие `WHERE` и `HAVING`: `WHERE` отбирает отдельные записи до
группировки, `HAVING` – группы после неё. `LEFT JOIN` в запросах 8, 12, 18,
19 сохраняет строки без пары (курс без студентов, тема без отметки), поэтому
вместо исчезновения строки в результате получается `0`. Результат без
строк (например, нет подходящих курсов) – корректный ответ, а не ошибка.

### 4.6. Параметризованные запросы

Значения (идентификатор из адреса, студент и порог из формы) передаются
запросу отдельно от его текста через знак `?`:

```python
conn.execute(QUERIES["courses_not_started"], (student_id, min_themes))
```

Склеивание строк и f-строки для подстановки значений не используются
(это проверяет тест `test_queries_use_parameters_not_string_building`).
Значение никогда не становится частью SQL, поэтому строка вида
`1; DROP TABLE users` не может изменить запрос – она просто не совпадает
ни с одним идентификатором.

### 4.7. Сравнение с JSON-хранилищем

JSON-файлы ПР1–ПР6 сохранены: консольная версия и скрипт импорта работают с
ними. Операции над данными соответствуют друг другу так:

| JSON и Python | SQLite |
|---|---|
| JSON-файл | база данных |
| объект Python | запись таблицы |
| поле объекта | столбец |
| список объектов | результирующая выборка |
| поиск в Python | `WHERE` |
| сортировка в Python | `ORDER BY` |
| часть списка | `LIMIT` и `OFFSET` |
| подсчёт в Python | агрегатные функции |
| группировка в Python | `GROUP BY` |

Преимущества базы: данные не загружаются целиком при каждом запросе;
отбор, сортировка и подсчёты выполняются там, где данные хранятся;
ограничения (`PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `NOT NULL`) не дают
записать несогласованные данные; несколько таблиц объединяются `JOIN`.

Важно: после ПР7 веб-приложение пишет только в SQLite, а консольная версия
(ПР3) – только в JSON. Эти хранилища не синхронизируются. JSON считается
исходными данными, перенесёнными в базу; общая работа консоли и веба с одной
базой появится при переходе на Django ORM.

## 5. Веб-интерфейс

Каждая view-функция открывает соединение с SQLite, выполняет запросы из
`sql/queries.sql`, собирает словарь контекста и вызывает `render()`:

```text
SQLite → SQL-запрос → sqlite3 → view → контекст → шаблон Django → HTML
```

HTML в Python-коде не формируется. Страницы:

| Адрес | View | Шаблон |
|---|---|---|
| `/` | `homepage.views.index()` | `homepage/index.html` |
| `/courses/` | `catalog.views.course_list()` | `catalog/course_list.html` |
| `/courses/available/` | `catalog.views.available_courses()` | `catalog/available.html` |
| `/courses/<int:course_id>/` | `catalog.views.course_detail()` | `catalog/course_detail.html` |
| `/courses/<int:course_id>/themes/<int:theme_id>/` | `catalog.views.theme_detail()` | `catalog/theme_detail.html` |
| `/courses/<int:course_id>/themes/<int:theme_id>/complete/` | `catalog.views.theme_complete()` (только POST) | – (редирект) |
| `/progress/` | `progress.views.progress_list()` | `progress/progress_list.html` |
| `/progress/statistics/` | `progress.views.statistics()` | `progress/statistics.html` |
| `/progress/<int:progress_id>/` | `progress.views.progress_detail()` | `progress/progress_detail.html` |
| `/login/` | `accounts.views.login_view()` | `accounts/login.html` |
| `/logout/` | `accounts.views.logout_view()` | – (редирект) |
| `/my/` | `accounts.views.my_courses()` | `accounts/my_courses.html` |

В адресе тем `theme_id` – номер темы внутри курса (`themes.number`), а не
идентификатор строки таблицы.

Навигация: «Главная | Курсы | Прогресс | Статистика» и ссылки входа. Поиск
курсов доступен со страницы «Курсы» («Найти курсы для студента»). Все
ссылки строятся через `{% url %}`.

Пользовательские сценарии, работающие с SQLite:

1. список курсов с числом тем и студентов (`/courses/`);
2. курс со списком тем и статусами для вошедшего студента;
3. список прогресса и карточка прогресса с процентом;
4. поиск курсов, которые выбранный студент ещё не начал, с условием на
   минимальное число тем (`/courses/available/?student=1&min_themes=0`);
5. статистика, в том числе популярные курсы с порогом
   (`/progress/statistics/?min_students=2`);
6. вход, «Мои курсы» и отметка темы пройденной (запись в базу).

Если курс, тема или прогресс не найдены, страница показывает сообщение и
возвращает код 404; для любых несуществующих адресов используется
`handler404`. Пустой результат запроса (например, нет подходящих курсов) –
не ошибка: страница показывает сообщение из ветки `{% empty %}`.

### Вход по имени

Авторизация упрощена: на `/login/` вводится имя студента из таблицы `users`
(регистр и пробелы по краям не важны, сравнение выполняется в Python, так
как встроенные функции SQLite не приводят кириллицу к одному регистру).
Идентификатор студента хранится в сессии на подписанных cookie, поэтому
собственная база Django для входа не нужна. Встроенная модель
`django.contrib.auth.User` не используется.

## 6. Django Template Language

* базовый шаблон `templates/base.html` с блоками `title` и `content`; все
  страницы наследуют его через `{% extends %}`;
* включаемые шаблоны: `includes/navigation.html`,
  `catalog/includes/course_card.html`, `catalog/includes/theme_status.html`,
  `progress/includes/progress_bar.html`;
* данные передаются через контекст; вошедший студент доступен во всех
  шаблонах как `current_user` (контекстный процессор
  `homepage.context_processors.current_user`, запрос `user_by_id`);
* циклы `{% for %}` с `{% empty %}`, условия `{% if %}`/`{% elif %}`;
* фильтры `length`, `default`, `default_if_none`, `join`, `floatformat`;
* именованные URL с пространствами имён (`catalog:course_detail`,
  `progress:statistics` и т. д.);
* статика в `homepage/static/homepage/`: `css/style.css`, `js/main.js`,
  `img/logo.png`.

Строки результата SQLite (`sqlite3.Row`) в шаблоне доступны по именам
столбцов: `{{ course.themes_count }}`, `{{ progress.percent|floatformat:0 }}`.

## 7. Структура проекта

```text
vuz-frameworks/
├── README.md
├── requirements.txt
├── pytest.ini
├── pyrightconfig.json
├── .flake8
├── manage.py
├── main.py            – консольное приложение (ПР3)
├── courses.py         – функции работы с курсами и прогрессом (консоль)
├── storage.py         – загрузка и сохранение JSON (консоль)
├── utils.py           – безопасный ввод для консоли
│
├── sql/               – SQL проекта (ПР7)
│   ├── schema.sql     – создание таблиц
│   └── queries.sql    – запросы проекта
├── db/                – слой базы данных (ПР7)
│   ├── database.py    – подключение к SQLite
│   ├── import_json.py – перенос данных из JSON
│   └── queries.py     – загрузка запросов и выполнение по имени
├── data/
│   ├── courses.json, users.json, progress.json – исходные данные (JSON)
│   └── tracker.sqlite – база данных SQLite
│
├── templates/         – базовый шаблон и меню
├── tracker/           – конфигурация Django-проекта
├── homepage/          – главная, страница 404, общая статика
│   ├── templates/homepage/, static/homepage/
│   ├── context_processors.py – current_user для шаблонов
│   ├── data.py        – вошедший студент, разбор параметров GET
│   └── views.py
├── accounts/          – вход, выход, «Мои курсы»
├── catalog/           – курсы, темы, поиск курсов
├── progress/          – прогресс и статистика
│
├── models/            – классы предметной области (ПР3)
└── tests/
    ├── conftest.py        – свежая временная база SQLite для каждого теста
    ├── test_courses.py    – консольная часть (ПР3)
    ├── test_web.py        – страницы (ПР5)
    ├── test_login.py      – вход по имени
    ├── test_themes.py     – темы и отметка пройденных (запись в SQLite)
    ├── test_templates.py  – шаблоны, include, url, фильтры, статика (ПР6)
    ├── test_db.py         – схема, ключи, импорт, запросы (ПР7)
    └── test_sql_pages.py  – страницы поиска и статистики (ПР7)
```

Приложение для курсов названо `catalog`, а не `courses`, потому что в корне
проекта уже есть модуль `courses.py` (ПР3). Файлы `models.py`, `admin.py` в
приложениях пока пустые. Не следует путать `models.py` приложений с пакетом
`models/` (классы ПР3) и файл `data/tracker.sqlite` с `db.sqlite3`: второй –
стандартная база Django из `settings.DATABASES`, в ПР7 она не используется
для данных проекта.

## 8. Запуск приложения

Подготовка окружения (Windows):

```text
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
```

База `data/tracker.sqlite` уже лежит в проекте. Чтобы создать её заново из
JSON: `python -m db.import_json --reset`.

Веб-версия:

```text
python manage.py runserver
```

После запуска открыть `http://127.0.0.1:8000/`. Консольная версия:
`python main.py`.

## 9. Тестирование и проверка качества

```text
python manage.py check
pytest -v
flake8 . --extend-exclude=venv
autopep8 --diff -r --exclude=venv .
pyright
```

Каждый тест работает с временной копией JSON и свежей временной базой SQLite,
созданной из `sql/schema.sql` и импортом из JSON, поэтому настоящие файлы
данных тесты не меняют.

## 10. Git

Коммиты ПР7 начинаются с метки `PR7:`:

```text
git add .
git commit -m "PR7: add SQLite database and SQL queries"
```

## 11. Текущий этап разработки

На ПР7 данные проекта перенесены из JSON в базу данных SQLite:

* создана база `data/tracker.sqlite`, таблицы созданы командами из
  `sql/schema.sql`;
* данные перенесены из JSON скриптом `db/import_json.py` с проверкой полноты;
* SQL-запросы сохранены в `sql/queries.sql`;
* Django-представления получают данные из SQLite через `sqlite3` и
  `sqlite3.Row`, передают их в существующие шаблоны через контекст;
* страницы списка курсов, прогресса, поиска курсов, «Мои курсы» и
  статистики работают с базой данных; тема отмечается пройденной записью в
  базу.

Реализовано ранее: Django-проект и четыре приложения (ПР5), шаблоны,
include, фильтры, статические файлы и именованные URL (ПР6), консольная
версия с JSON (ПР3).

На следующих практических работах база данных будет подключена к Django с
использованием Django ORM, будут добавлены формы, настоящая аутентификация,
API, контейнеризация и CI/CD.
