from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from courses import find_user_by_name
from homepage.data import SESSION_KEY, find_session_user, load_all


def login_view(request: HttpRequest) -> HttpResponse:
    """Вход по имени студента (без пароля)."""
    _, users, _ = load_all()
    error = ""
    if request.method == "POST":
        user = find_user_by_name(users, request.POST.get("name", ""))
        if user is not None:
            request.session[SESSION_KEY] = user.id
            return redirect("accounts:my_courses")
        error = "Студент с таким именем не найден."

    context = {
        "error": error,
        "student_names": [user.name for user in users],
    }
    return render(request, "accounts/login.html", context)


def logout_view(request: HttpRequest) -> HttpResponse:
    """Выход: очистка сессии."""
    request.session.flush()
    return redirect("homepage:index")


def my_courses(request: HttpRequest) -> HttpResponse:
    """Курсы и прогресс вошедшего студента."""
    courses, users, _ = load_all()
    user = find_session_user(request, users)
    if user is None:
        return redirect("accounts:login")

    my_progresses = []
    other_courses = []
    for course in courses:
        progress = user.get_progress(course.id)
        if progress is None:
            other_courses.append(course)
        else:
            my_progresses.append(progress)

    context = {
        "student": user,
        "my_progresses": my_progresses,
        "other_courses": other_courses,
    }
    return render(request, "accounts/my_courses.html", context)
