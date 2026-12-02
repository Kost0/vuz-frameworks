from pathlib import Path

import pytest
from django.test import Client
from django.utils import timezone

from progress.models import CompletedTheme, Progress
from models import Course, Theme
from storage import load_courses, save_courses
from slugs import PY_URL, GO_URL

THEME_URL = f"{PY_URL}themes/2/"
COMPLETE_URL = f"{PY_URL}themes/2/complete/"


@pytest.fixture
def client() -> Client:
    return Client()


def test_theme_content_defaults_and_roundtrip():
    assert Theme(1, "A").content == ""
    theme = Theme(1, "A", "Текст темы")
    restored = Theme.from_data(theme.to_data())
    assert restored.content == "Текст темы"
    assert Theme.from_data({"id": 1, "name": "A"}).content == ""


def test_save_and_load_courses_keep_theme_content(tmp_path: Path):
    course = Course(1, "Python", [Theme(1, "A", "Текст A")])
    path = str(tmp_path / "courses.json")
    save_courses(path, [course])
    loaded = load_courses(path)
    assert loaded[0].themes[0].content == "Текст A"
    assert loaded[0].themes[0].id == 1


def test_data_files_have_content_for_every_theme(temp_data_dir: Path):
    courses = load_courses(str(temp_data_dir / "courses.json"))
    assert courses
    assert all(theme.content for c in courses for theme in c.themes)


def test_theme_page_shows_content(client: Client):
    html = client.get(f"{PY_URL}themes/1/").content.decode()
    assert "Переменная хранит значение" in html


def test_theme_page_for_guest_suggests_login(client: Client):
    html = client.get(THEME_URL).content.decode()
    assert "Войдите" in html
    assert "Отметить пройденной" not in html


def test_complete_requires_login(client: Client):
    response = client.post(COMPLETE_URL)
    assert response.status_code == 302
    assert response["Location"] == "/login/"


def test_complete_rejects_get(client: Client):
    client.post("/login/", {"name": "Студент"})
    assert client.get(COMPLETE_URL).status_code == 405


def test_mark_theme_creates_progress_for_new_course(client: Client):
    client.post("/login/", {"name": "Студент"})
    response = client.post(f"{GO_URL}themes/1/complete/")
    assert response.status_code == 302
    assert response["Location"] == f"{GO_URL}themes/1/"
    progress = Progress.objects.get(user_id=1, course_id=2)
    assert progress.pk == 4
    marks = CompletedTheme.objects.filter(progress=progress)
    assert [(m.theme_id, m.completed_at) for m in marks] == [
        (6, timezone.localdate())
    ]
    assert "прогресс: 25%" in client.get("/my/").content.decode()


def test_mark_theme_twice_is_safe(client: Client):
    client.post("/login/", {"name": "Анна"})
    for _ in range(2):
        client.post(f"{PY_URL}themes/2/complete/")
    assert CompletedTheme.objects.count() == 7
    assert Progress.objects.count() == 3
    assert "прогресс: 40%" in client.get("/my/").content.decode()


def test_marked_theme_is_shown_as_completed(client: Client):
    client.post("/login/", {"name": "Студент"})
    before = client.get(f"{PY_URL}themes/4/").content.decode()
    assert "Отметить пройденной" in before
    client.post(f"{PY_URL}themes/4/complete/")
    html = client.get(f"{PY_URL}themes/4/").content.decode()
    assert "Вы прошли тему" in html
    assert "Отметить пройденной" not in html
    assert "Прошли тему: Студент" in html


def test_marking_does_not_change_json_files(
    client: Client, temp_data_dir: Path
):
    before = (temp_data_dir / "progress.json").read_text("utf-8")
    client.post("/login/", {"name": "Анна"})
    client.post(f"{PY_URL}themes/3/complete/")
    assert (temp_data_dir / "progress.json").read_text("utf-8") == before


@pytest.mark.parametrize(
    "url",
    [
        "/courses/999/themes/1/complete/",
        f"{PY_URL}themes/999/complete/",
    ],
)
def test_complete_missing_objects_return_404(client: Client, url: str):
    client.post("/login/", {"name": "Студент"})
    assert client.post(url).status_code == 404
