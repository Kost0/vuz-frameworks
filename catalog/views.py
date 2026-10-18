from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from db.database import connect
from db.queries import (
    fetch_all,
    fetch_one,
    find_progress_id,
    mark_theme_completed,
)
from homepage.data import get_current_student, parse_int
from homepage.views import not_found


def course_list(request: HttpRequest) -> HttpResponse:
    with connect() as conn:
        courses = fetch_all(conn, "courses_overview")
    context = {
        "courses": courses,
    }
    return render(request, "catalog/course_list.html", context)


def available_courses(request: HttpRequest) -> HttpResponse:
    """Поиск курсов, которые студент ещё не начал.

    Студент и минимальное число тем приходят из формы (GET-параметры
    `student` и `min_themes`) и передаются в запрос параметрами `?`.
    """
    student_id = parse_int(request.GET.get("student"))
    min_themes = parse_int(request.GET.get("min_themes"))
    if min_themes is None or min_themes < 0:
        min_themes = 0

    student = None
    courses = []
    error = ""
    with connect() as conn:
        students = fetch_all(conn, "students_list")
        if student_id is not None:
            student = fetch_one(conn, "user_by_id", (student_id,))
            if student is None:
                error = "Студент не найден."
            else:
                courses = fetch_all(
                    conn, "courses_not_started", (student_id, min_themes)
                )
    context = {
        "students": students,
        "student": student,
        "student_id": student_id,
        "min_themes": min_themes,
        "courses": courses,
        "error": error,
    }
    return render(request, "catalog/available.html", context)


def course_detail(request: HttpRequest, course_id: int) -> HttpResponse:
    themes = []
    with connect() as conn:
        course = fetch_one(conn, "course_by_id", (course_id,))
        if course is not None:
            user = get_current_student(request, conn)
            progress_id = find_progress_id(
                conn, None if user is None else user["id"], course_id
            )
            themes = fetch_all(
                conn, "theme_statuses", (progress_id, course_id)
            )

    context = {
        "course": course,
        "themes": themes,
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
    """Страница темы. `theme_id` в адресе – номер темы внутри курса."""
    theme = None
    completed_by: list[str] = []
    theme_completed = False
    with connect() as conn:
        course = fetch_one(conn, "course_by_id", (course_id,))
        if course is not None:
            theme = fetch_one(
                conn, "theme_in_course", (course_id, theme_id)
            )
        if theme is not None:
            students = fetch_all(conn, "theme_completed_by", (theme["id"],))
            completed_by = [row["user_name"] for row in students]
            user = get_current_student(request, conn)
            theme_completed = user is not None and any(
                row["user_id"] == user["id"] for row in students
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
    with connect() as conn:
        user = get_current_student(request, conn)
        if user is None:
            return redirect("accounts:login")

        course = fetch_one(conn, "course_by_id", (course_id,))
        if course is None:
            return not_found(
                request,
                "Курс не найден",
                reverse("catalog:course_list"),
                "← к списку курсов",
            )
        theme = fetch_one(conn, "theme_in_course", (course_id, theme_id))
        if theme is None:
            return not_found(
                request,
                "Тема не найдена",
                reverse("catalog:course_detail", args=[course_id]),
                "← к курсу",
            )

        mark_theme_completed(
            conn,
            user["id"],
            course["id"],
            theme["id"],
            timezone.localdate().isoformat(),
        )
    return redirect(
        "catalog:theme_detail",
        course_id=course_id,
        theme_id=theme_id,
    )
