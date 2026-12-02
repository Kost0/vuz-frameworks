"""Вспомогательные функции веб-слоя: вошедший студент и параметры GET.

Данные страниц берутся из базы Django через ORM (ПР9). JSON-файлы
каталога data/ и база ПР7 используются только скриптами переноса данных
и консольной версией (ПР3).
"""

from django.http import HttpRequest

from accounts.models import User
from catalog.models import Course, Theme
from progress.models import Progress

SESSION_KEY = "user_id"

# Наибольшее целое, которое SQLite может хранить (знаковое 64-битное).
MAX_DB_INTEGER = 2**63 - 1


def get_session_user_id(request: HttpRequest) -> int | None:
    """Вернуть id вошедшего студента из сессии (или None)."""
    user_id = request.session.get(SESSION_KEY)
    if isinstance(user_id, int):
        return user_id
    return None


def get_current_student(request: HttpRequest) -> User | None:
    """Найти в базе вошедшего студента (None – гость или студент удалён)."""
    user_id = get_session_user_id(request)
    if user_id is None:
        return None
    return User.objects.filter(pk=user_id).first()


def parse_int(value: str | None) -> int | None:
    """Разобрать целое число из параметра GET.

    Возвращает None, если это не число или оно не помещается в целое
    SQLite: такое значение вызвало бы ошибку при выполнении запроса.
    """
    if value is None:
        return None
    try:
        number = int(value.strip())
    except ValueError:
        return None
    if abs(number) > MAX_DB_INTEGER:
        return None
    return number


def get_totals() -> dict[str, int]:
    """Общее количество курсов, тем, студентов и записей о прогрессе."""
    return {
        "courses_count": Course.objects.count(),
        "themes_count": Theme.objects.count(),
        "students_count": User.objects.count(),
        "progress_count": Progress.objects.count(),
    }
