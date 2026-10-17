from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from courses import find_course_by_id, mark_theme_completed
from homepage.data import (
    build_theme_rows,
    find_session_user,
    load_all,
    save_progress,
)
from homepage.views import not_found


def course_list(request: HttpRequest) -> HttpResponse:
    courses, _, _ = load_all()
    context = {
        "courses": courses,
    }
    return render(request, "catalog/course_list.html", context)


def course_detail(request: HttpRequest, course_id: int) -> HttpResponse:
    courses, users, _ = load_all()
    course = find_course_by_id(courses, course_id)

    theme_rows = []
    if course is not None:
        user = find_session_user(request, users)
        progress = user.get_progress(course.id) if user else None
        theme_rows = build_theme_rows(course, progress)

    context = {
        "course": course,
        "theme_rows": theme_rows,
    }
    return render(
        request,
        "catalog/course_detail.html",
        context,
        status=404 if course is None else 200,
    )


def theme_detail(
    request: HttpRequest, course_id: int, theme_id: int
) -> HttpResponse:
    courses, users, progresses = load_all()
    course = find_course_by_id(courses, course_id)
    theme = course.get_theme_by_id(theme_id) if course else None

    completed_by: list[str] = []
    theme_completed = False
    if course is not None and theme is not None:
        completed_by = [
            progress.user.name
            for progress in progresses
            if progress.course.id == course.id
            and progress.is_theme_completed(theme)
        ]
        user = find_session_user(request, users)
        progress = user.get_progress(course.id) if user else None
        theme_completed = (
            progress is not None and progress.is_theme_completed(theme)
        )

    context = {
        "course": course,
        "theme": theme,
        "completed_by": completed_by,
        "theme_completed": theme_completed,
    }
    return render(
        request,
        "catalog/theme_detail.html",
        context,
        status=404 if theme is None else 200,
    )


@require_POST
def theme_complete(
    request: HttpRequest, course_id: int, theme_id: int
) -> HttpResponse:
    """Отметить тему пройденной для вошедшего студента."""
    courses, users, progresses = load_all()
    user = find_session_user(request, users)
    if user is None:
        return redirect("accounts:login")

    course = find_course_by_id(courses, course_id)
    if course is None:
        return not_found(
            request,
            "Курс не найден",
            reverse("catalog:course_list"),
            "← к списку курсов",
        )
    theme = course.get_theme_by_id(theme_id)
    if theme is None:
        return not_found(
            request,
            "Тема не найдена",
            reverse("catalog:course_detail", args=[course.id]),
            "← к курсу",
        )

    mark_theme_completed(user, course, theme.name, progresses)
    save_progress(progresses)
    return redirect(
        "catalog:theme_detail",
        course_id=course.id,
        theme_id=theme.id,
    )
