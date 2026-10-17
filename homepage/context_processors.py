"""Контекстные процессоры: данные, доступные во всех шаблонах."""

from django.http import HttpRequest

from homepage.data import get_current_user
from models import User


def current_user(request: HttpRequest) -> dict[str, User | None]:
    """Добавить в контекст каждого шаблона вошедшего студента.

    Переменная `current_user` используется в навигации
    (templates/includes/navigation.html).
    """
    return {"current_user": get_current_user(request)}
