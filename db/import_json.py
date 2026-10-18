"""Перенос данных проекта из JSON-файлов в базу SQLite (ПР7).

Запуск из корня проекта:

    python -m db.import_json            – первый импорт
    python -m db.import_json --reset    – заменить данные в базе данными
                                          из JSON (отметки пройденных
                                          тем, сделанные в вебе, будут
                                          удалены)

Порядок импорта важен из-за внешних ключей: сначала переносятся
таблицы, на которые ссылаются другие (users, courses), затем зависимые
(themes, progress, completed_themes). Иначе SQLite отклонит вставку
строки, которая ссылается на ещё не существующую запись.
"""

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from db.database import BASE_DIR, create_schema, get_connection
from db.queries import fetch_all

DATA_DIR = BASE_DIR / "data"

USERS_FILE = "users.json"
COURSES_FILE = "courses.json"
PROGRESS_FILE = "progress.json"

# Порядок удаления обратный порядку импорта: сначала зависимые таблицы.
DELETE_STATEMENTS = (
    "DELETE FROM completed_themes",
    "DELETE FROM progress",
    "DELETE FROM themes",
    "DELETE FROM courses",
    "DELETE FROM users",
)


@dataclass
class SourceData:
    """Содержимое JSON-файлов проекта (ПР1–ПР6)."""

    users: list[dict[str, Any]]
    courses: dict[str, dict[str, Any]]
    progress: list[dict[str, Any]]

    def expected_counts(self) -> dict[str, int]:
        """Сколько записей должно оказаться в каждой таблице."""
        return {
            "users": len(self.users),
            "courses": len(self.courses),
            "themes": sum(
                len(course.get("themes", []))
                for course in self.courses.values()
            ),
            "progress": len(self.progress),
            "completed_themes": sum(
                len(item.get("completed_theme_ids", []))
                for item in self.progress
            ),
        }


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def read_source_data(data_dir: Path = DATA_DIR) -> SourceData:
    """Прочитать три JSON-файла из каталога data_dir."""
    users = load_json(data_dir / USERS_FILE)
    if isinstance(users, dict):
        users = list(users.values())
    return SourceData(
        users=users,
        courses=load_json(data_dir / COURSES_FILE),
        progress=load_json(data_dir / PROGRESS_FILE),
    )


def import_users(conn: sqlite3.Connection, users: list[dict]) -> None:
    conn.executemany(
        """
        INSERT INTO users (id, name, email)
        VALUES (?, ?, ?)
        """,
        [(int(user["id"]), user["name"], user["email"]) for user in users],
    )


def import_courses(
    conn: sqlite3.Connection, courses: dict[str, dict]
) -> None:
    """Перенести курсы и вложенные в них темы.

    В JSON курсы хранятся словарём «id курса → данные», а темы лежат
    списком внутри курса. В базе это две таблицы: у темы появляется
    ссылка course_id, а исходный номер темы сохраняется в поле number.
    """
    conn.executemany(
        """
        INSERT INTO courses (id, name)
        VALUES (?, ?)
        """,
        [
            (int(course_id), course["name"])
            for course_id, course in courses.items()
        ],
    )
    themes = []
    for course_id, course in courses.items():
        for index, theme in enumerate(course.get("themes", []), start=1):
            themes.append(
                (
                    int(course_id),
                    int(theme.get("id", index)),
                    theme["name"],
                    theme.get("content", ""),
                )
            )
    conn.executemany(
        """
        INSERT INTO themes (course_id, number, name, content)
        VALUES (?, ?, ?, ?)
        """,
        themes,
    )


def import_progress(
    conn: sqlite3.Connection, progress: list[dict]
) -> None:
    """Перенести прогресс и списки пройденных тем.

    Список completed_theme_ids из JSON превращается в строки таблицы
    completed_themes. В JSON хранятся номера тем внутри курса, а в
    таблице – глобальные идентификаторы тем, поэтому нужный themes.id
    находится подзапросом по паре (course_id, number).
    """
    conn.executemany(
        """
        INSERT INTO progress (id, user_id, course_id)
        VALUES (?, ?, ?)
        """,
        [
            (int(item["id"]), int(item["user_id"]), int(item["course_id"]))
            for item in progress
        ],
    )
    marks = [
        (int(item["id"]), int(item["course_id"]), int(number))
        for item in progress
        for number in item.get("completed_theme_ids", [])
    ]
    cursor = conn.executemany(
        """
        INSERT INTO completed_themes (progress_id, theme_id)
        SELECT ?, themes.id
        FROM themes
        WHERE themes.course_id = ?
          AND themes.number = ?
        """,
        marks,
    )
    if cursor.rowcount != len(marks):
        raise ValueError(
            "В progress.json есть отметки о несуществующих темах: "
            f"добавлено {cursor.rowcount} из {len(marks)}"
        )


def count_rows(conn: sqlite3.Connection) -> dict[str, int]:
    """Количество записей в каждой таблице (запрос table_counts)."""
    return {
        row["table_name"]: row["rows_count"]
        for row in fetch_all(conn, "table_counts")
    }


def verify_import(conn: sqlite3.Connection, source: SourceData) -> None:
    """Сравнить число записей в таблицах с содержимым JSON-файлов.

    Если импорт прошёл не полностью, функция сообщает, в каких таблицах
    записей меньше (или больше), чем в исходных файлах.
    """
    expected = source.expected_counts()
    actual = count_rows(conn)
    problems = [
        f"{table}: в JSON {count}, в базе {actual.get(table, 0)}"
        for table, count in expected.items()
        if actual.get(table, 0) != count
    ]
    if problems:
        raise ValueError("Импорт неполный – " + "; ".join(problems))


def import_all(
    conn: sqlite3.Connection, data_dir: Path = DATA_DIR
) -> dict[str, int]:
    """Перенести все данные в правильном порядке и проверить результат.

    Транзакцию (commit/rollback) завершает вызывающий код.
    """
    source = read_source_data(data_dir)
    import_users(conn, source.users)
    import_courses(conn, source.courses)
    import_progress(conn, source.progress)
    verify_import(conn, source)
    return count_rows(conn)


def has_data(conn: sqlite3.Connection) -> bool:
    return any(count_rows(conn).values())


def clear_data(conn: sqlite3.Connection) -> None:
    """Удалить все записи (таблицы остаются)."""
    for statement in DELETE_STATEMENTS:
        conn.execute(statement)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Перенос данных из JSON-файлов каталога data/ в SQLite."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="заменить уже имеющиеся в базе данные данными из JSON",
    )
    args = parser.parse_args(argv)

    conn = get_connection()
    try:
        create_schema(conn)
        if has_data(conn):
            if not args.reset:
                print(
                    "База данных уже содержит данные. Чтобы заменить их "
                    "данными из JSON, запустите: "
                    "python -m db.import_json --reset",
                    file=sys.stderr,
                )
                return 1
            clear_data(conn)
        counts = import_all(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print("Импорт завершён. Записей в таблицах:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
