"""Подключение к базе данных SQLite (ПР7).

Модуль не зависит от Django: его используют и веб-представления,
и скрипт переноса данных `python -m db.import_json`.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Файл базы данных. Путь считается от корня проекта, поэтому не
# зависит от каталога, из которого запущена программа.
DB_PATH = BASE_DIR / "data" / "tracker.sqlite"

# Команды создания таблиц.
SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Создать соединение с базой данных и настроить его.

    * `row_factory = sqlite3.Row` – к полям результата можно обращаться
      по имени: `row["name"]` в Python и `{{ row.name }}` в шаблоне,
      а не по номеру столбца;
    * `PRAGMA foreign_keys = ON` – SQLite проверяет внешние ключи
      (по умолчанию проверка выключена и действует только для
      текущего соединения, поэтому включается при каждом подключении).
    """
    conn = sqlite3.connect(DB_PATH if db_path is None else db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def connect(
    db_path: str | Path | None = None,
) -> Iterator[sqlite3.Connection]:
    """Соединение, которое гарантированно закрывается после блока with."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def create_schema(conn: sqlite3.Connection) -> None:
    """Выполнить sql/schema.sql: создать таблицы, если их ещё нет."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema)


def main() -> None:
    """Показать, какая база используется и что в ней лежит.

    Запуск из корня проекта: python -m db.database
    """
    # Импорт здесь, чтобы не создавать цикл: db.queries импортирует
    # BASE_DIR из этого модуля.
    from db.queries import fetch_all

    print(f"Файл базы данных: {DB_PATH}")
    print(f"Файл существует: {DB_PATH.exists()}")
    with connect() as conn:
        foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        print(f"Проверка внешних ключей (foreign_keys): {foreign_keys}")
        for row in fetch_all(conn, "table_counts"):
            print(f"{row['table_name']}: {row['rows_count']}")


if __name__ == "__main__":
    main()
