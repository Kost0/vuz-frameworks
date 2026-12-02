from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from accounts.models import User
from catalog.models import Course
from homepage.data import SESSION_KEY, get_current_student
from progress.models import Progress


def login_view(request: HttpRequest) -> HttpResponse:
    """Вход по имени студента (без пароля)."""
    error = ""
    if request.method == "POST":
        # iexact: имя ищется без учёта регистра; пробелы по краям
        # отбрасываются. Для кириллицы это работает благодаря
        # homepage/sqlite_like.py.
        name = request.POST.get("name", "").strip()
        student = User.objects.filter(name__iexact=name).first()
        if student is not None:
            request.session[SESSION_KEY] = student.pk
            return redirect("accounts:my_courses")
        error = "Студент с таким именем не найден."

    context = {
        "error": error,
        "student_names": list(
            User.objects.values_list("name", flat=True)
        ),
    }
    return render(request, "accounts/login.html", context)


def logout_view(request: HttpRequest) -> HttpResponse:
    """Выход: очистка сессии."""
    request.session.flush()
    return redirect("homepage:index")


def my_courses(request: HttpRequest) -> HttpResponse:
    """Курсы и прогресс вошедшего студента."""
    student = get_current_student(request)
    if student is None:
        return redirect("accounts:login")

    context = {
        "student": student,
        "my_progresses": (
            Progress.objects.with_stats()
            .select_related("course")
            .filter(user=student)
            .order_by("course_id")
        ),
        "other_courses": (
            Course.objects.not_started_by(student).order_by("id")
        ),
    }
    return render(request, "accounts/my_courses.html", context)
