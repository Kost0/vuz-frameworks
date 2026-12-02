"""Тесты ПР6: шаблоны Django, include, url, фильтры и статика."""

import inspect
import re
from pathlib import Path
from typing import Any

import pytest
from django.contrib.staticfiles import finders
from django.template import engines
from django.test import Client
from django.urls import NoReverseMatch, reverse

import accounts.views
import catalog.views
import homepage.views
import progress.views
from accounts.models import User
from catalog.models import Course
from progress.models import CompletedTheme, Progress
from slugs import PY_URL, GO_URL


@pytest.fixture
def client() -> Client:
    return Client()


def template_names(response: Any) -> list[str]:
    """Имена шаблонов, использованных при формировании ответа."""
    return [template.name for template in response.templates]


@pytest.mark.parametrize(
    ("url", "template"),
    [
        ("/", "homepage/index.html"),
        ("/courses/", "catalog/course_list.html"),
        (PY_URL, "catalog/course_detail.html"),
        (f"{PY_URL}themes/1/", "catalog/theme_detail.html"),
        ("/progress/", "progress/progress_list.html"),
        ("/progress/1/", "progress/progress_detail.html"),
        ("/login/", "accounts/login.html"),
        ("/courses/available/", "catalog/available.html"),
        ("/progress/statistics/", "progress/statistics.html"),
    ],
)
def test_pages_extend_base_and_include_navigation(
    client: Client, url: str, template: str
):
    names = template_names(client.get(url))
    assert template in names
    assert "base.html" in names
    assert "includes/navigation.html" in names


def test_course_list_uses_course_card_include(client: Client):
    response = client.get("/courses/")
    names = template_names(response)
    assert names.count("catalog/includes/course_card.html") == 2


def test_status_include_is_shared_by_two_pages(client: Client):
    client.post("/login/", {"name": "Студент"})
    course_page = template_names(client.get(PY_URL))
    progress_page = template_names(client.get("/progress/1/"))
    assert "catalog/includes/theme_status.html" in course_page
    assert "catalog/includes/theme_status.html" in progress_page


def test_status_shows_both_states(client: Client):
    html = client.get("/progress/1/").content.decode()
    assert "theme-status-done" in html
    assert "theme-status-pending" in html


def test_context_is_passed_to_template(client: Client):
    response = client.get("/courses/")
    assert len(response.context["courses"]) == 2
    response = client.get(PY_URL)
    assert response.context["course"].name == "Разработка на Python"


def test_filters_length_and_default(client: Client):
    html = client.get("/courses/").content.decode()
    assert "Всего курсов: 2" in html
    assert "Тем в курсе: 5" in html
    source = '{{ name|default:"Без названия" }}'
    template = engines["django"].from_string(source)
    assert template.render({"name": ""}) == "Без названия"
    assert template.render({"name": "Курс"}) == "Курс"


def test_filters_join_and_floatformat(client: Client):
    html = client.get(f"{PY_URL}themes/1/").content.decode()
    assert "Прошли тему: Студент, Анна" in html
    assert "Прошли тему: никто" in client.get(
        f"{GO_URL}themes/4/"
    ).content.decode()
    assert "Пройдено: 60%" in client.get("/progress/1/").content.decode()


def test_links_are_built_with_url_tag(client: Client):
    html = client.get("/").content.decode()
    for href in (
        "/courses/",
        "/progress/",
        "/progress/statistics/",
        "/login/",
        "/my/",
    ):
        assert f'href="{href}"' in html
    course_html = client.get("/courses/").content.decode()
    assert f'href="{PY_URL}"' in course_html
    assert f'href="{GO_URL}"' in course_html


def test_url_names_use_namespaces():
    assert reverse("homepage:index") == "/"
    assert reverse("catalog:course_list") == "/courses/"
    assert (
        reverse("catalog:course_detail", args=["razrabotka-na-python-1"])
        == PY_URL
    )
    assert (
        reverse(
            "catalog:theme_detail", args=["razrabotka-na-python-1", 2]
        )
        == f"{PY_URL}themes/2/"
    )
    assert reverse("progress:progress_detail", args=[3]) == "/progress/3/"
    assert reverse("accounts:login") == "/login/"
    assert reverse("catalog:available") == "/courses/available/"
    assert reverse("progress:statistics") == "/progress/statistics/"
    with pytest.raises(NoReverseMatch):
        reverse("course_list")


def test_empty_collections_use_empty_branch(client: Client):
    CompletedTheme.objects.all().delete()
    Progress.objects.all().delete()
    Course.objects.all().delete()
    User.objects.all().delete()
    assert "Курсы не найдены." in client.get("/courses/").content.decode()
    html = client.get("/progress/").content.decode()
    assert "Записей о прогрессе пока нет." in html
    assert "Курсы пока не добавлены." in client.get("/").content.decode()
    stats = client.get("/progress/statistics/").content.decode()
    assert "Данные отсутствуют." in stats


def test_missing_course_page_shows_message_and_404(client: Client):
    response = client.get("/courses/999/")
    html = response.content.decode()
    assert response.status_code == 404
    assert "Курс не найден" in html
    assert "← к списку курсов" in html


def test_missing_theme_page_shows_message_and_404(client: Client):
    response = client.get(f"{PY_URL}themes/999/")
    html = response.content.decode()
    assert response.status_code == 404
    assert "Тема не найдена" in html
    assert f'href="{PY_URL}"' in html


def test_missing_progress_page_shows_message_and_404(client: Client):
    response = client.get("/progress/999/")
    assert response.status_code == 404
    assert "Прогресс не найден" in response.content.decode()


def test_unknown_address_uses_custom_404_template(client: Client):
    response = client.get("/nonexistent/")
    assert response.status_code == 404
    assert "homepage/not_found.html" in template_names(response)
    assert "404 – страница не найдена" in response.content.decode()


def test_base_template_connects_static_files(client: Client):
    html = client.get("/").content.decode()
    assert "/static/homepage/css/style.css" in html
    assert "/static/homepage/js/main.js" in html
    assert "/static/homepage/img/logo.png" in html
    assert 'id="current-year"' in html


@pytest.mark.parametrize(
    "path",
    [
        "homepage/css/style.css",
        "homepage/js/main.js",
        "homepage/img/logo.png",
    ],
)
def test_static_files_are_found(path: str):
    assert finders.find(path) is not None


def test_custom_css_is_applied_to_components(client: Client):
    css = Path(finders.find("homepage/css/style.css") or "").read_text("utf-8")
    assert ".course-card" in css
    assert ".theme-status" in css
    assert "course-card" in client.get("/courses/").content.decode()


def test_guest_and_student_navigation_differ(client: Client):
    guest = client.get("/").content.decode()
    assert "Войти" in guest
    assert "Выйти" not in guest
    client.post("/login/", {"name": "Анна"})
    student = client.get("/").content.decode()
    assert "Выйти" in student
    assert "Войти" not in student


def test_course_page_marks_completed_themes_for_student(client: Client):
    guest_html = client.get(PY_URL).content.decode()
    assert "theme-status" not in guest_html
    client.post("/login/", {"name": "Студент"})
    html = client.get(PY_URL).content.decode()
    assert html.count("theme-status-done") == 3
    assert html.count("theme-status-pending") == 2


def test_views_do_not_build_html_in_python():
    assert not hasattr(homepage.views, "page")
    for module in (homepage.views, catalog.views, progress.views,
                   accounts.views):
        source = inspect.getsource(module)
        assert "HttpResponse(" not in source
        assert not re.search(r"(?<![\w.])page\(", source)
        assert not re.search(r"</?[a-z][a-z0-9]*[\s>/]", source)
