import sqlite3

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from db.database import connect
from db.queries import fetch_all
from homepage.data import SESSION_KEY, get_current_student


def find_student_by_name(
    students: list[sqlite3.Row], name: str
) -> sqlite3.Row | None:
    """Найти студента по имени без учёта регистра и пробелов по краям.

    Сравнение выполняется в Python: встроенные функции SQLite (LOWER,
    NOCASE) не умеют приводить к одному регистру кириллицу.
    """
    wanted = name.strip().casefold()
    for student in students:
        if student["name"].casefold() == wanted:
            return student
    return None


def login_view(request: HttpRequest) -> HttpResponse:
    """Вход по имени студента (без пароля)."""
    with connect() as conn:
        students = fetch_all(conn, "students_list")
    error = ""
    if request.method == "POST":
        student = find_student_by_name(students, request.POST.get("name", ""))
        if student is not None:
            request.session[SESSION_KEY] = student["id"]
            return redirect("accounts:my_courses")
        error = "Студент с таким именем не найден."

    context = {
        "error": error,
        "student_names": [student["name"] for student in students],
    }
    return render(request, "accounts/login.html", context)


def logout_view(request: HttpRequest) -> HttpResponse:
    """Выход: очистка сессии."""
    request.session.flush()
    return redirect("homepage:index")


def my_courses(request: HttpRequest) -> HttpResponse:
    """Курсы и прогресс вошедшего студента."""
    with connect() as conn:
        student = get_current_student(request, conn)
        if student is None:
            return redirect("accounts:login")
        my_progresses = fetch_all(conn, "student_progress", (student["id"],))
        other_courses = fetch_all(
            conn, "courses_not_started", (student["id"], 0)
        )

    context = {
        "student": student,
        "my_progresses": my_progresses,
        "other_courses": other_courses,
    }
    return render(request, "accounts/my_courses.html", context)
