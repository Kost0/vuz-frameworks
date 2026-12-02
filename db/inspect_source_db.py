"""Инспекция исходной базы ПР7 (только чтение).

Запуск из корня проекта:

    python db/inspect_source_db.py

Скрипт выводит таблицы базы data/tracker.sqlite, их столбцы и число
записей. Результат нужен перед переносом данных в модели Django
(db/import_sqlite_to_orm.py): по нему проверяют названия таблиц и
столбцов и количество записей, которое должно появиться в новой базе.
"""

import sqlite3
import sys
from pathlib import Path

# Корень проекта: скрипт лежит в подкаталоге db, на уровень выше – корень.
BASE_DIR = Path(__file__).resolve().parent.parent

# Исходная база, созданная в ПР7.
SOURCE_DB = BASE_DIR / "data" / "tracker.sqlite"


def quote_identifier(name: str) -> str:
    """Экранировать имя таблицы для подстановки в SQL.

    Имена берутся из служебной таблицы sqlite_master, а не от
    пользователя; кавычки нужны на случай необычных имён.
    """
    return '"' + name.replace('"', '""') + '"'


def inspect_database(source_db: Path = SOURCE_DB) -> dict[str, int]:
    """Вывести описание таблиц и вернуть число записей в каждой."""
    if not source_db.exists():
        raise FileNotFoundError(f"Исходная база не найдена: {source_db}")

    counts: dict[str, int] = {}
    # Режим mode=ro открывает файл только для чтения: исходная база
    # не может быть изменена даже по ошибке.
    uri = f"file:{source_db.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        for table in tables:
            name = table["name"]
            quoted = quote_identifier(name)
            print(f"\nТаблица: {name}")
            print("Столбцы:")
            pragma = "PRAGMA table_info(" + quoted + ")"
            for column in connection.execute(pragma):
                print(
                    f"  имя={column['name']}, "
                    f"тип={column['type']}, "
                    f"NOT NULL={column['notnull']}, "
                    f"PRIMARY KEY={column['pk']}"
                )
            query = "SELECT COUNT(*) FROM " + quoted
            counts[name] = connection.execute(query).fetchone()[0]
            print(f"Количество записей: {counts[name]}")
    return counts


def main() -> int:
    print(f"Исходная база: {SOURCE_DB}")
    inspect_database()
    return 0


if __name__ == "__main__":
    sys.exit(main())
