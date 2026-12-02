import pytest
from django.test import Client

from courses import find_course_by_id, find_progress_by_id
from models import Course, Progress, Theme, User
from slugs import PY_URL


@pytest.fixture
def client() -> Client:
    return Client()


def test_find_course_by_id():
    course = Course(1, "Python", [Theme(1, "A")])
    assert find_course_by_id([course], 1) is course
    assert find_course_by_id([course], 999) is None


def test_find_progress_by_id():
    user = User(1, "Иван", "ivan@example.com")
    course = Course(1, "Python", [Theme(1, "A")])
    progress = Progress(1, user, course)
    assert find_progress_by_id([progress], 1) is progress
    assert find_progress_by_id([progress], 999) is None


def test_course_get_theme_by_id():
    theme = Theme(1, "A")
    course = Course(1, "Python", [theme])
    assert course.get_theme_by_id(1) is theme
    assert course.get_theme_by_id(999) is None


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/courses/",
        PY_URL,
        f"{PY_URL}themes/1/",
        "/progress/",
        "/progress/1/",
        "/progress/statistics/",
        "/courses/available/",
        "/login/",
    ],
)
def test_pages_return_200(client: Client, url: str):
    response = client.get(url)
    assert response.status_code == 200
    assert "<!DOCTYPE html>" in response.content.decode()


def test_course_page_shows_domain_data(client: Client):
    html = client.get(PY_URL).content.decode()
    assert "Разработка на Python" in html
    assert "Переменные" in html


@pytest.mark.parametrize(
    "url",
    [
        "/courses/999/",
        f"{PY_URL}themes/999/",
        "/progress/999/",
        "/nonexistent/",
    ],
)
def test_missing_objects_return_404(client: Client, url: str):
    response = client.get(url)
    assert response.status_code == 404
    assert "<!DOCTYPE html>" in response.content.decode()
