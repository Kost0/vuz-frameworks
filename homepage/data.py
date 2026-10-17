"""Загрузка данных предметной области ПР3 для веб-страниц."""

from dataclasses import dataclass

from django.conf import settings
from django.http import HttpRequest

from courses import find_user_by_id
from models import Course, Progress, Theme, User
from storage import (
    load_courses,
    load_progresses,
    load_users,
    save_progresses,
)

SESSION_KEY = "user_id"


@dataclass
class ThemeRow:
    """Строка списка тем: тема и признак её прохождения."""

    theme: Theme
    completed: bool


def load_all() -> tuple[list[Course], list[User], list[Progress]]:
    """Загрузить курсы, пользователей и прогресс из каталога data/."""
    courses = load_courses(str(settings.DATA_DIR / "courses.json"))
    users = load_users(str(settings.DATA_DIR / "users.json"))
    progresses = load_progresses(
        str(settings.DATA_DIR / "progress.json"),
        users,
        courses,
    )
    return courses, users, progresses


def save_progress(progresses: list[Progress]) -> None:
    """Сохранить прогресс в data/progress.json."""
    save_progresses(str(settings.DATA_DIR / "progress.json"), progresses)


def get_session_user_id(request: HttpRequest) -> int | None:
    """Вернуть id вошедшего студента из сессии (или None)."""
    user_id = request.session.get(SESSION_KEY)
    if isinstance(user_id, int):
        return user_id
    return None


def get_current_user(request: HttpRequest) -> User | None:
    """Вернуть вошедшего студента без загрузки курсов и прогресса."""
    user_id = get_session_user_id(request)
    if user_id is None:
        return None
    users = load_users(str(settings.DATA_DIR / "users.json"))
    return find_user_by_id(users, user_id)


def find_session_user(
    request: HttpRequest, users: list[User]
) -> User | None:
    """Найти вошедшего студента среди уже загруженных пользователей."""
    user_id = get_session_user_id(request)
    if user_id is None:
        return None
    return find_user_by_id(users, user_id)


def build_theme_rows(
    course: Course, progress: Progress | None
) -> list[ThemeRow]:
    """Подготовить для шаблона темы курса с отметкой о прохождении.

    Шаблон Django не умеет вызывать методы с аргументами, поэтому
    проверка `is_theme_completed()` выполняется здесь, а не в HTML.
    """
    return [
        ThemeRow(
            theme=theme,
            completed=(
                progress is not None and progress.is_theme_completed(theme)
            ),
        )
        for theme in course.themes
    ]
