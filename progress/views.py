from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from db.database import connect
from db.queries import fetch_all, fetch_one
from homepage.data import parse_int

DEFAULT_MIN_STUDENTS = 2


def progress_list(request: HttpRequest) -> HttpResponse:
    with connect() as conn:
        progresses = fetch_all(conn, "progress_list")
    context = {
        "progresses": progresses,
    }
    return render(request, "progress/progress_list.html", context)


def progress_detail(
    request: HttpRequest, progress_id: int
) -> HttpResponse:
    themes = []
    with connect() as conn:
        progress = fetch_one(conn, "progress_by_id", (progress_id,))
        if progress is not None:
            themes = fetch_all(
                conn,
                "theme_statuses",
                (progress_id, progress["course_id"]),
            )

    context = {
        "progress": progress,
        "themes": themes,
    }
    return render(
        request,
        "progress/progress_detail.html",
        context,
        status=404 if progress is None else 200,
    )


def statistics(request: HttpRequest) -> HttpResponse:
    """Статистика: агрегатные запросы, группировка и фильтрация групп.

    Порог для «популярных курсов» задаётся параметром GET
    `min_students` и передаётся в запрос с HAVING параметром `?`.
    """
    min_students = parse_int(request.GET.get("min_students"))
    if min_students is None or min_students < 0:
        min_students = DEFAULT_MIN_STUDENTS

    with connect() as conn:
        context = {
            "totals": fetch_one(conn, "totals_counts"),
            "marks": fetch_one(conn, "marks_summary"),
            "themes_stats": fetch_one(conn, "themes_stats"),
            "course_stats": fetch_all(conn, "course_students_stats"),
            "student_stats": fetch_all(conn, "student_activity_stats"),
            "popular_courses": fetch_all(
                conn, "popular_courses", (min_students,)
            ),
            "min_students": min_students,
        }
    return render(request, "progress/statistics.html", context)
