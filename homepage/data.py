"""Вспомогательные функции веб-слоя: вошедший студент и параметры GET.

Данные страниц берутся из базы SQLite (пакет `db`, ПР7). JSON-файлы
каталога data/ используются только скриптом переноса db/import_json.py
и консольной версией (ПР3).
"""

import sqlite3

from django.http import HttpRequest

from db.queries import fetch_one

SESSION_KEY = "user_id"


def get_session_user_id(request: HttpRequest) -> int | None:
    """Вернуть id вошедшего студента из сессии (или None)."""
    user_id = request.session.get(SESSION_KEY)
    if isinstance(user_id, int):
        return user_id
    return None


def get_current_student(
    request: HttpRequest, conn: sqlite3.Connection
) -> sqlite3.Row | None:
    """Найти в базе вошедшего студента (None – гость или студент удалён)."""
    user_id = get_session_user_id(request)
    if user_id is None:
        return None
    return fetch_one(conn, "user_by_id", (user_id,))


def parse_int(value: str | None) -> int | None:
    """Разобрать целое число из параметра GET (None, если это не число)."""
    if value is None:
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None
