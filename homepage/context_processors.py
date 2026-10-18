"""Контекстные процессоры: данные, доступные во всех шаблонах."""

import sqlite3

from django.http import HttpRequest

from db.database import connect
from homepage.data import get_current_student


def current_user(request: HttpRequest) -> dict[str, sqlite3.Row | None]:
    """Добавить в контекст каждого шаблона вошедшего студента.

    Переменная `current_user` используется в навигации
    (templates/includes/navigation.html). Студент читается из базы
    SQLite запросом user_by_id; к его полям в шаблоне обращаются по
    именам: {{ current_user.name }}.
    """
    with connect() as conn:
        return {"current_user": get_current_student(request, conn)}
