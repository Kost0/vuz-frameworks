from django.core.paginator import Paginator
from django.db.models import (
    Avg,
    Case,
    CharField,
    Count,
    Exists,
    F,
    Max,
    Min,
    OuterRef,
    Q,
    Sum,
    Value,
    When,
)
from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from catalog.models import Course, Theme
from homepage.data import get_current_student, get_totals, parse_int
from homepage.views import not_found
from progress.forms import ProgressFilterForm, ProgressForm
from progress.models import CompletedTheme, Progress

DEFAULT_MIN_STUDENTS = 2

# Допустимые значения сортировки: параметр `sort` из адреса сопоставляется
# с полями модели здесь, а не подставляется в order_by() напрямую.
SORT_FIELDS = {
    "id": ("id",),
    "student": ("user_name", "id"),
    "course": ("course_name", "id"),
    "percent": ("-percent", "id"),
    "percent_asc": ("percent", "id"),
}
DEFAULT_SORT = "id"

# Размер страницы по умолчанию (допустимые значения – в ProgressFilterForm).
DEFAULT_PER_PAGE = 5


def progress_list(request: HttpRequest) -> HttpResponse:
    """Список прогресса: форма фильтрации, поиск, сортировка, страницы.

    Параметры GET читает форма ProgressFilterForm: она проверяет типы,
    существование студента и курса и допустимость значений выбора.
    Порядок обработки важен: фильтры и поиск, затем сортировка и только
    потом разбиение на страницы.
    """
    # Пустой GET даёт несвязанную форму: фильтры не применяются.
    form = ProgressFilterForm(request.GET or None)
    if form.is_bound:
        form.is_valid()
    # После неудачной проверки cleaned_data содержит только корректные
    # поля: ошибочные значения в запрос не попадают.
    data = form.cleaned_data if form.is_bound else {}
    student = data.get("student")
    course = data.get("course")
    query = data.get("q") or ""
    status = data.get("status") or "all"
    start_date = data.get("start_date")
    sort = data.get("sort") or DEFAULT_SORT
    per_page = data.get("per_page") or DEFAULT_PER_PAGE

    progresses = Progress.objects.with_stats()
    if student is not None:
        progresses = progresses.filter(user=student)
    if course is not None:
        progresses = progresses.filter(course=course)
    if start_date is not None:
        progresses = progresses.filter(start_date=start_date)
    if query:
        # Поиск по двум строковым полям связанных моделей: имени студента
        # и названию курса.
        progresses = progresses.filter(
            Q(user__name__icontains=query)
            | Q(course__name__icontains=query)
        )
    if status != "all":
        progresses = progresses.filter(status=status)

    # annotate(F(...)) даёт полям связанных моделей короткие имена, а
    # values() оставляет только нужные страницы поля. Результат –
    # словари, поэтому select_related() здесь не нужен.
    progresses = (
        progresses.annotate(
            user_name=F("user__name"),
            course_name=F("course__name"),
            course_slug=F("course__slug"),
            status_label=Case(
                *[
                    When(status=value, then=Value(label))
                    for value, label in Progress.Status.choices
                ],
                output_field=CharField(),
            ),
        )
        .order_by(*SORT_FIELDS[sort])
        .values(
            "id",
            "user_id",
            "user_name",
            "course_id",
            "course_name",
            "course_slug",
            "start_date",
            "status",
            "status_label",
            "themes_count",
            "completed_count",
            "percent",
        )
    )

    paginator = Paginator(progresses, per_page)
    # get_page() не падает на некорректном номере: для «abc» вернёт
    # первую страницу, а для слишком большого числа – последнюю.
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "form": form,
        "progresses": page_obj,
        "page_obj": page_obj,
        "query": query,
        "status": status,
        "sort": sort,
        "per_page": per_page,
    }
    return render(request, "progress/progress_list.html", context)


def progress_create(request: HttpRequest) -> HttpResponse:
    """Создание записи о прогрессе: GET показывает форму, POST сохраняет."""
    if request.method == "POST":
        form = ProgressForm(request.POST)
        if form.is_valid():
            progress = form.save()
            messages.success(request, "Запись о прогрессе создана.")
            return redirect("progress:progress_detail", progress.pk)
    else:
        # Начальные значения действуют только для пустой формы.
        initial: dict[str, object] = {"start_date": timezone.localdate()}
        student = get_current_student(request)
        if student is not None:
            initial["user"] = student
        form = ProgressForm(initial=initial)
    context = {
        "form": form,
        "title": "Новая запись о прогрессе",
        "submit_label": "Создать",
    }
    return render(request, "progress/progress_form.html", context)


def progress_edit(request: HttpRequest, progress_id: int) -> HttpResponse:
    """Редактирование активной записи о прогрессе.

    Запись передаётся в форму как instance: форма заполняется её
    значениями, а save() обновляет эту же строку, а не создаёт новую.
    Прекращённые и завершённые записи через адрес не изменить (404).
    """
    progress = get_object_or_404(Progress.objects.active(), pk=progress_id)
    if request.method == "POST":
        form = ProgressForm(request.POST, instance=progress)
        if form.is_valid():
            form.save()
            messages.success(request, "Изменения сохранены.")
            return redirect("progress:progress_detail", progress.pk)
    else:
        form = ProgressForm(instance=progress)
    context = {
        "form": form,
        "progress": progress,
        "title": f"Редактирование записи №{progress.pk}",
        "submit_label": "Сохранить",
    }
    return render(request, "progress/progress_form.html", context)


@require_POST
def progress_drop(request: HttpRequest, progress_id: int) -> HttpResponse:
    """Прекратить прохождение курса (запись не удаляется).

    Только POST: GET-запрос получает ответ 405 и ничего не меняет.
    """
    progress = get_object_or_404(Progress.objects.active(), pk=progress_id)
    progress.drop()
    messages.success(request, "Прохождение курса прекращено.")
    return redirect("progress:progress_list")


def progress_detail(
    request: HttpRequest, progress_id: int
) -> HttpResponse:
    try:
        # select_related() загружает студента и курс тем же запросом.
        progress = get_object_or_404(
            Progress.objects.with_stats().select_related("user", "course"),
            pk=progress_id,
        )
    except Http404:
        return not_found(
            request,
            "Прогресс не найден",
            reverse("progress:progress_list"),
            "← к списку прогресса",
            "Запись о прогрессе с указанным идентификатором отсутствует.",
        )

    marks = CompletedTheme.objects.filter(
        progress=progress, theme=OuterRef("pk")
    )
    themes = (
        Theme.objects.filter(course_id=progress.course_id)
        .annotate(completed=Exists(marks))
        .order_by("number")
    )
    context = {
        "progress": progress,
        "themes": themes,
    }
    return render(request, "progress/progress_detail.html", context)


def statistics(request: HttpRequest) -> HttpResponse:
    """Статистика: агрегаты, группировка и фильтрация групп.

    Порог для «популярных курсов» задаётся параметром GET
    `min_students` и применяется к результату группировки.
    """
    min_students = parse_int(request.GET.get("min_students"))
    if min_students is None or min_students < 0:
        min_students = DEFAULT_MIN_STUDENTS

    # aggregate() считает одно значение по всей таблице. Count("pk")
    # считает все строки, Count("completed_at") – только с датой
    # (значения NULL пропускаются).
    marks = CompletedTheme.objects.aggregate(
        marks_total=Count("pk"),
        marks_dated=Count("completed_at"),
    )
    marks["marks_undated"] = marks["marks_total"] - marks["marks_dated"]

    # Сначала annotate() считает темы в каждом курсе, затем aggregate()
    # находит минимум, максимум, среднее и сумму по этим числам.
    themes_stats = Course.objects.annotate(
        themes_in_course=Count("themes")
    ).aggregate(
        min_themes=Min("themes_in_course"),
        max_themes=Max("themes_in_course"),
        avg_themes=Avg("themes_in_course"),
        total_themes=Sum("themes_in_course"),
    )

    # Условная агрегация: Count(filter=Q(...)) считает только записи
    # нужного статуса, поэтому отменённые и завершённые не смешиваются
    # с активными. total – все записи без условия.
    Status = Progress.Status
    statuses = Progress.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status=Status.ACTIVE)),
        completed=Count("id", filter=Q(status=Status.COMPLETED)),
        dropped=Count("id", filter=Q(status=Status.DROPPED)),
    )

    context = {
        "totals": get_totals(),
        "statuses": statuses,
        "marks": marks,
        "themes_stats": themes_stats,
        "course_stats": Course.objects.annotate(
            students_count=Count("progresses", distinct=True),
            marks_count=Count("progresses__completed_marks"),
        ).order_by("-students_count", "name"),
        "student_stats": User.objects.annotate(
            courses_count=Count("progresses", distinct=True),
            marks_count=Count("progresses__completed_marks"),
        ).order_by("-marks_count", "name"),
        "popular_courses": Course.objects.annotate(
            students_count=Count("progresses")
        )
        .filter(students_count__gte=min_students)
        .order_by("-students_count", "name"),
        "min_students": min_students,
    }
    return render(request, "progress/statistics.html", context)
