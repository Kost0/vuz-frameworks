"""Перенос данных из базы ПР7 в таблицы Django (ПР9).

Запуск из корня проекта (после `python manage.py migrate`):

    python db/import_sqlite_to_orm.py

Исходная база data/tracker.sqlite открывается только для чтения и не
меняется. Данные записываются через ORM в базу, указанную в настройках
DATABASES (db.sqlite3), с сохранением первичных ключей, поэтому все
связи между записями остаются прежними.

Порядок переноса важен из-за внешних ключей: сначала независимые
сущности (студенты, курсы), затем темы, прогресс и отметки о прохождении.
Скрипт можно запускать повторно: update_or_create() обновляет записи
с теми же идентификаторами, а не создаёт дубликаты.
"""

import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

import django
from django.db import transaction

# Корень проекта: скрипт лежит в подкаталоге db, на уровень выше – корень.
BASE_DIR = Path(__file__).resolve().parent.parent

# Исходная база, созданная в ПР7. Скрипт её не изменяет.
SOURCE_DB = BASE_DIR / "data" / "tracker.sqlite"

TABLES = ("users", "courses", "themes", "progress", "completed_themes")


def setup_django() -> None:
    """Подключить настройки проекта, если скрипт запущен отдельно.

    При запуске `python db/import_sqlite_to_orm.py` Python ищет модули
    в каталоге скрипта, поэтому корень проекта добавляется в пути поиска
    вручную, иначе пакет `tracker` не будет найден.
    """
    sys.path.insert(0, str(BASE_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tracker.settings")
    django.setup()


def read_rows(connection: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    return connection.execute(query).fetchall()


def parse_date(value: str | None) -> date | None:
    """Строка YYYY-MM-DD из исходной базы → объект date (или None)."""
    return None if value is None else date.fromisoformat(value)


def source_counts(connection: sqlite3.Connection) -> dict[str, int]:
    """Сколько записей в каждой таблице исходной базы."""
    return {
        table: connection.execute(
            "SELECT COUNT(*) FROM " + table
        ).fetchone()[0]
        for table in TABLES
    }


def target_counts() -> dict[str, int]:
    """Сколько записей в таблицах Django (через ORM)."""
    from accounts.models import User
    from catalog.models import Course, Theme
    from progress.models import CompletedTheme, Progress

    return {
        "users": User.objects.count(),
        "courses": Course.objects.count(),
        "themes": Theme.objects.count(),
        "progress": Progress.objects.count(),
        "completed_themes": CompletedTheme.objects.count(),
    }


def check_source(
    users: list[sqlite3.Row],
    courses: list[sqlite3.Row],
    themes: list[sqlite3.Row],
    progresses: list[sqlite3.Row],
    marks: list[sqlite3.Row],
) -> None:
    """Проверить ссылки между записями исходной базы до переноса.

    Все внешние ключи должны указывать на существующие записи, иначе
    связи после переноса будут потеряны или нарушены.
    """
    user_ids = {row["id"] for row in users}
    course_ids = {row["id"] for row in courses}
    theme_ids = {row["id"] for row in themes}
    progress_ids = {row["id"] for row in progresses}
    problems = []
    for row in themes:
        if row["course_id"] not in course_ids:
            problems.append(f"тема {row['id']}: нет курса {row['course_id']}")
    for row in progresses:
        if row["user_id"] not in user_ids:
            problems.append(
                f"прогресс {row['id']}: нет студента {row['user_id']}"
            )
        if row["course_id"] not in course_ids:
            problems.append(
                f"прогресс {row['id']}: нет курса {row['course_id']}"
            )
    for row in marks:
        if row["progress_id"] not in progress_ids:
            problems.append(f"отметка: нет прогресса {row['progress_id']}")
        if row["theme_id"] not in theme_ids:
            problems.append(f"отметка: нет темы {row['theme_id']}")
    if problems:
        raise ValueError(
            "В исходной базе нарушены связи – " + "; ".join(problems)
        )


def import_data(source_db: Path = SOURCE_DB) -> dict[str, int]:
    """Перенести данные из source_db в базу Django, вернуть число записей.

    Всё выполняется одной транзакцией: при ошибке изменения откатываются,
    и частичный перенос не сохраняется.
    """
    from accounts.models import User
    from catalog.models import Course, Theme
    from progress.models import CompletedTheme, Progress

    if not source_db.exists():
        raise FileNotFoundError(f"Исходная база не найдена: {source_db}")

    # mode=ro: исходная база открывается только для чтения.
    uri = f"file:{source_db.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        users = read_rows(
            connection, "SELECT id, name, email FROM users ORDER BY id"
        )
        courses = read_rows(
            connection, "SELECT id, name FROM courses ORDER BY id"
        )
        themes = read_rows(
            connection,
            "SELECT id, course_id, number, name, content "
            "FROM themes ORDER BY id",
        )
        progresses = read_rows(
            connection,
            "SELECT id, user_id, course_id FROM progress ORDER BY id",
        )
        marks = read_rows(
            connection,
            "SELECT progress_id, theme_id, completed_at "
            "FROM completed_themes ORDER BY progress_id, theme_id",
        )
        expected = source_counts(connection)

    check_source(users, courses, themes, progresses, marks)
    with transaction.atomic():
        for row in users:
            User.objects.update_or_create(
                pk=row["id"],
                defaults={"name": row["name"], "email": row["email"]},
            )
        for row in courses:
            Course.objects.update_or_create(
                pk=row["id"],
                defaults={"name": row["name"]},
            )
        for row in themes:
            Theme.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "course_id": row["course_id"],
                    "number": row["number"],
                    "name": row["name"],
                    "content": row["content"],
                },
            )
        for row in progresses:
            Progress.objects.update_or_create(
                pk=row["id"],
                defaults={
                    "user_id": row["user_id"],
                    "course_id": row["course_id"],
                },
            )
        for row in marks:
            CompletedTheme.objects.update_or_create(
                progress_id=row["progress_id"],
                theme_id=row["theme_id"],
                defaults={"completed_at": parse_date(row["completed_at"])},
            )
        # Статус выводится из отметок: все темы пройдены – «Завершено».
        # Прекращённый вручную прогресс при повторном переносе не трогаем.
        for progress in Progress.objects.exclude(
            status=Progress.Status.DROPPED
        ):
            progress.sync_status()
        actual = target_counts()
        missing = [
            f"{table}: в исходной базе {count}, в новой {actual[table]}"
            for table, count in expected.items()
            if actual[table] < count
        ]
        if missing:
            # Исключение откатывает транзакцию.
            raise ValueError("Перенос неполный – " + "; ".join(missing))
    return actual


def main() -> int:
    setup_django()
    counts = import_data()
    print("Перенос данных завершён.")
    print(f"Курсов: {counts['courses']}")
    print(f"Студентов: {counts['users']}")
    print(f"Тем: {counts['themes']}")
    print(f"Записей о прогрессе: {counts['progress']}")
    print(f"Отметок о прохождении: {counts['completed_themes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
