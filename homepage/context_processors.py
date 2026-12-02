"""Контекстные процессоры: данные, доступные во всех шаблонах."""

from django.http import HttpRequest

from accounts.models import User
from catalog.models import Course
from homepage.data import get_current_student


def current_user(request: HttpRequest) -> dict[str, User | None]:
    """Добавить в контекст каждого шаблона вошедшего студента.

    Переменная `current_user` используется в навигации
    (templates/includes/navigation.html). Студент читается из базы через
    ORM; в шаблоне к его полям обращаются через точку:
    {{ current_user.name }}.
    """
    return {"current_user": get_current_student(request)}


SITE_NAME = "Трекер обучения"


def site_info(request: HttpRequest) -> dict[str, str | int]:
    """Общие данные сайта для всех шаблонов.

    В отличие от словаря context в отдельном представлении, процессор
    срабатывает при каждом render() и не требует повторять код в каждой
    view. Значения выводятся в подвале base.html.
    """
    return {
        "site_name": SITE_NAME,
        "courses_total": Course.objects.count(),
    }
