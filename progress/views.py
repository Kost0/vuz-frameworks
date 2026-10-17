from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from courses import find_progress_by_id
from homepage.data import build_theme_rows, load_all


def progress_list(request: HttpRequest) -> HttpResponse:
    _, _, progresses = load_all()
    context = {
        "progresses": progresses,
    }
    return render(request, "progress/progress_list.html", context)


def progress_detail(
    request: HttpRequest, progress_id: int
) -> HttpResponse:
    _, _, progresses = load_all()
    progress = find_progress_by_id(progresses, progress_id)

    theme_rows = []
    if progress is not None:
        theme_rows = build_theme_rows(progress.course, progress)

    context = {
        "progress": progress,
        "theme_rows": theme_rows,
    }
    return render(
        request,
        "progress/progress_detail.html",
        context,
        status=404 if progress is None else 200,
    )
