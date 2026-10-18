"""Работа с SQL-запросами проекта (ПР7).

Тексты запросов хранятся в файле sql/queries.sql – в одном месте,
где их можно проверить в SQLite CLI. Здесь они загружаются по имени,
которое указано в строке `-- name: ...` перед каждым запросом.

Значения в запросы передаются только параметрами `?`: текст запроса
и данные пользователя никогда не склеиваются в одну строку.
"""

import re
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from db.database import BASE_DIR

QUERIES_PATH = BASE_DIR / "sql" / "queries.sql"

_NAME_PATTERN = re.compile(r"^--\s*name:\s*(\w+)\s*$", re.MULTILINE)


def load_queries(path: Path = QUERIES_PATH) -> dict[str, str]:
    """Прочитать queries.sql и вернуть словарь «имя запроса → SQL»."""
    text = path.read_text(encoding="utf-8")
    markers = list(_NAME_PATTERN.finditer(text))
    queries: dict[str, str] = {}
    for index, marker in enumerate(markers):
        if index + 1 < len(markers):
            end = markers[index + 1].start()
        else:
            end = len(text)
        lines = text[marker.end():end].splitlines()
        sql = "\n".join(
            line for line in lines if not line.lstrip().startswith("--")
        )
        queries[marker.group(1)] = sql.strip()
    return queries


QUERIES = load_queries()


def fetch_all(
    conn: sqlite3.Connection, name: str, params: Sequence[Any] = ()
) -> list[sqlite3.Row]:
    """Выполнить запрос по имени и вернуть все строки результата."""
    return conn.execute(QUERIES[name], params).fetchall()


def fetch_one(
    conn: sqlite3.Connection, name: str, params: Sequence[Any] = ()
) -> sqlite3.Row | None:
    """Выполнить запрос по имени и вернуть первую строку (или None)."""
    return conn.execute(QUERIES[name], params).fetchone()


def find_progress_id(
    conn: sqlite3.Connection, user_id: int | None, course_id: int
) -> int | None:
    """Вернуть id прогресса студента по курсу (None, если его нет)."""
    if user_id is None:
        return None
    row = fetch_one(conn, "progress_for_user_course", (user_id, course_id))
    return None if row is None else int(row["id"])


def mark_theme_completed(
    conn: sqlite3.Connection,
    user_id: int,
    course_id: int,
    theme_id: int,
    day: str,
) -> int:
    """Отметить тему пройденной и вернуть id прогресса студента.

    Запись прогресса создаётся, если студент ещё не начинал курс.
    Повторная отметка безопасна: INSERT OR IGNORE не добавляет дубликат.
    Оба запроса выполняются в одной транзакции.
    """
    with conn:
        conn.execute(QUERIES["progress_ensure"], (user_id, course_id))
        progress_id = find_progress_id(conn, user_id, course_id)
        if progress_id is None:
            raise RuntimeError("Не удалось создать запись прогресса")
        conn.execute(
            QUERIES["theme_mark_completed"], (progress_id, theme_id, day)
        )
    return progress_id
