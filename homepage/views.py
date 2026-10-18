from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from db.database import connect
from db.queries import fetch_all, fetch_one

LATEST_COURSES_LIMIT = 3


def index(request: HttpRequest) -> HttpResponse:
    """Главная: сводные числа и последние добавленные курсы."""
    with connect() as conn:
        totals = fetch_one(conn, "totals_counts")
        latest_courses = fetch_all(
            conn, "courses_latest", (LATEST_COURSES_LIMIT,)
        )
    context = {
        "totals": totals,
        "latest_courses": latest_courses,
    }
    return render(request, "homepage/index.html", context)


def not_found(
    request: HttpRequest,
    message: str,
    back_url: str,
    back_text: str,
    details: str = "",
) -> HttpResponse:
    """Страница с сообщением об ошибке и кодом статуса 404."""
    context = {
        "message": message,
        "details": details,
        "back_url": back_url,
        "back_text": back_text,
    }
    return render(
        request,
        "homepage/not_found.html",
        context,
        status=404,
    )


def page_not_found(
    request: HttpRequest, exception: Exception
) -> HttpResponse:
    """Обработчик handler404: страница не найдена."""
    return not_found(
        request,
        "404 – страница не найдена",
        reverse("homepage:index"),
        "На главную",
        "Проверьте адрес или вернитесь на главную.",
    )
