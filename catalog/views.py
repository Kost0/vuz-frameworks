from django.contrib import messages
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from catalog.forms import CourseImageForm
from catalog.models import Course, Theme, annotate_counts
from homepage.data import get_current_student, parse_int
from homepage.views import not_found
from progress.models import CompletedTheme, Progress


def course_not_found(request: HttpRequest) -> HttpResponse:
    return not_found(
        request,
        "Курс не найден",
        reverse("catalog:course_list"),
        "← к списку курсов",
        "Курс с указанным идентификатором отсутствует.",
    )


def theme_not_found(request: HttpRequest, course: Course) -> HttpResponse:
    return not_found(
        request,
        "Тема не найдена",
        course.get_absolute_url(),
        "← к курсу",
        "Тема с указанным идентификатором отсутствует в этом курсе.",
    )


def course_list(request: HttpRequest) -> HttpResponse:
    """Список курсов с поиском по названию курса и названиям его тем."""
    query = request.GET.get("q", "").strip()
    courses = Course.objects.search(query) if query else Course.objects.all()
    context = {
        "courses": annotate_counts(courses).order_by("id"),
        "query": query,
    }
    return render(request, "catalog/course_list.html", context)


def available_courses(request: HttpRequest) -> HttpResponse:
    """Поиск курсов, которые студент ещё не начал.

    Студент и минимальное число тем приходят из формы (GET-параметры
    `student` и `min_themes`) и проверяются до выполнения запроса.
    """
    student_id = parse_int(request.GET.get("student"))
    min_themes = parse_int(request.GET.get("min_themes"))
    if min_themes is None or min_themes < 0:
        min_themes = 0

    student = None
    courses = Course.objects.none()
    error = ""
    if student_id is not None:
        student = User.objects.filter(pk=student_id).first()
        if student is None:
            error = "Студент не найден."
        else:
            courses = (
                Course.objects.available_for(student)
                .filter(themes_count__gte=min_themes)
                .order_by("id")
            )
    context = {
        "students": User.objects.order_by("name"),
        "student": student,
        "student_id": student_id,
        "min_themes": min_themes,
        "courses": courses,
        "error": error,
    }
    return render(request, "catalog/available.html", context)


def course_redirect(request: HttpRequest, course_id: int) -> HttpResponse:
    """Старый адрес с числовым идентификатором ведёт на адрес со slug."""
    try:
        course = get_object_or_404(Course, pk=course_id)
    except Http404:
        return course_not_found(request)
    return redirect(course, permanent=True)


def theme_redirect(
    request: HttpRequest, course_id: int, theme_id: int
) -> HttpResponse:
    """Старый адрес темы с числовым идентификатором курса."""
    try:
        course = get_object_or_404(Course, pk=course_id)
    except Http404:
        return course_not_found(request)
    return redirect(
        "catalog:theme_detail",
        slug=course.slug,
        theme_id=theme_id,
        permanent=True,
    )


def course_detail(request: HttpRequest, slug: str) -> HttpResponse:
    """Страница курса: курс ищется по slug из адреса."""
    try:
        course = get_object_or_404(Course, slug=slug)
    except Http404:
        return course_not_found(request)

    themes = Theme.objects.filter(course=course).order_by("number")
    student = get_current_student(request)
    if student is not None:
        # Exists() добавляет к каждой теме признак «пройдена студентом»:
        # подзапрос ищет отметку этого студента по данной теме.
        marks = CompletedTheme.objects.filter(
            progress__user=student, theme=OuterRef("pk")
        )
        themes = themes.annotate(completed=Exists(marks))

    context = {
        "course": course,
        "themes": themes,
    }
    return render(request, "catalog/course_detail.html", context)


def course_image(request: HttpRequest, slug: str) -> HttpResponse:
    """Загрузка или замена изображения курса.

    Файл приходит в request.FILES, поэтому форме передаются и данные
    POST, и файлы; в шаблоне форма отправляется как multipart/form-data.
    """
    try:
        course = get_object_or_404(Course, slug=slug)
    except Http404:
        return course_not_found(request)
    if request.method == "POST":
        form = CourseImageForm(request.POST, request.FILES, instance=course)
        if form.is_valid():
            form.save()
            messages.success(request, "Изображение курса сохранено.")
            return redirect(course)
    else:
        form = CourseImageForm(instance=course)
    context = {"course": course, "form": form}
    return render(request, "catalog/course_image_form.html", context)


def theme_detail(
    request: HttpRequest, slug: str, theme_id: int
) -> HttpResponse:
    """Страница темы. `theme_id` в адресе – номер темы внутри курса."""
    try:
        course = get_object_or_404(Course, slug=slug)
    except Http404:
        return course_not_found(request)
    try:
        theme = get_object_or_404(Theme, course=course, number=theme_id)
    except Http404:
        return theme_not_found(request, course)

    marks = CompletedTheme.objects.filter(theme=theme)
    completed_by = marks.order_by("progress_id").values_list(
        "progress__user__name", flat=True
    )
    student = get_current_student(request)
    theme_completed = (
        student is not None and marks.filter(progress__user=student).exists()
    )

    context = {
        "course": course,
        "theme": theme,
        "completed_by": list(completed_by),
        "theme_completed": theme_completed,
    }
    return render(request, "catalog/theme_detail.html", context)


@require_POST
def theme_complete(
    request: HttpRequest, slug: str, theme_id: int
) -> HttpResponse:
    """Отметить тему пройденной для вошедшего студента."""
    student = get_current_student(request)
    if student is None:
        return redirect("accounts:login")

    # get() ждёт ровно одну запись: при её отсутствии бросает
    # DoesNotExist, а несколько записей вызвали бы MultipleObjectsReturned
    # (для пары курс + номер темы это исключено уникальным ограничением).
    try:
        course = Course.objects.get(slug=slug)
    except Course.DoesNotExist:
        return course_not_found(request)
    try:
        theme = Theme.objects.get(course=course, number=theme_id)
    except Theme.DoesNotExist:
        return theme_not_found(request, course)

    # Прогресс и отметка создаются одной транзакцией: либо обе записи,
    # либо ни одной.
    with transaction.atomic():
        # Берётся последняя запись студента по курсу (при необходимости
        # прекращённая возобновится); если записи нет, создаётся новая.
        progress = Progress.objects.current_for(student, course)
        if progress is None:
            progress = Progress.objects.create(user=student, course=course)
        progress.mark_completed(theme, timezone.localdate())
    return redirect(
        "catalog:theme_detail",
        slug=course.slug,
        theme_id=theme_id,
    )
