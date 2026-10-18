"""Тесты ПР7: страницы, которые получают данные из SQLite."""

import re

import pytest
from django.test import Client

from db.database import connect


@pytest.fixture
def client() -> Client:
    return Client()


def page_text(client: Client, url: str) -> str:
    """Текст основной части страницы без HTML-разметки."""
    html = client.get(url).content.decode()
    main = re.search(r"<main.*?</main>", html, re.DOTALL)
    assert main is not None
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", main.group(0)))


def test_pages_show_data_changed_in_database(client: Client):
    """Название курса меняется в базе – страницы показывают новое."""
    with connect() as conn:
        conn.execute(
            "UPDATE courses SET name = ? WHERE id = ?",
            ("Python – обновлено", 1),
        )
        conn.commit()
    assert "Python – обновлено" in page_text(client, "/courses/")
    assert "Python – обновлено" in page_text(client, "/courses/1/")
    assert "Python – обновлено" in page_text(client, "/progress/")
    assert "Python – обновлено" in page_text(client, "/")


def test_json_changes_do_not_affect_pages(client: Client, temp_data_dir):
    (temp_data_dir / "courses.json").write_text("{}", "utf-8")
    assert "Разработка на Python" in page_text(client, "/courses/")


def test_courses_page_shows_counts_from_sql(client: Client):
    text = page_text(client, "/courses/")
    assert "Тем в курсе: 5" in text
    assert "Тем в курсе: 4" in text
    assert "Студентов: 2" in text
    assert "Студентов: 1" in text


def test_home_page_shows_summary_and_latest_courses(client: Client):
    text = page_text(client, "/")
    assert "Курсов: 2" in text
    assert "тем: 9" in text
    assert "студентов: 2" in text
    assert "записей о прогрессе: 3" in text
    assert text.index("Разработка на Go") < text.index("Разработка на Python")


def test_progress_pages_show_percent_from_sql(client: Client):
    text = page_text(client, "/progress/")
    assert "Студент: Разработка на Python – 60%" in text
    assert "Анна: Разработка на Go – 50%" in text
    assert "Анна: Разработка на Python – 20%" in text
    detail = page_text(client, "/progress/2/")
    assert "Пройдено: 50% (2 из 4 тем)" in detail
    assert "Основы пройдена" in detail
    assert "Конкурентность не пройдена" in detail


def test_available_page_without_student_shows_only_form(client: Client):
    text = page_text(client, "/courses/available/")
    assert "– выберите студента –" in text
    assert "Студент:" in text
    assert "уже начал" not in text
    assert "не найден" not in text


def test_available_page_finds_courses_not_started(client: Client):
    text = page_text(client, "/courses/available/?student=1&min_themes=0")
    assert "Студент: Студент (минимум тем: 0)" in text
    assert "Разработка на Go" in text
    assert "тем: 4" in text


def test_available_page_changing_condition_changes_result(client: Client):
    url = "/courses/available/?student=1&min_themes=5"
    assert "Подходящих курсов нет" in page_text(client, url)
    anna = page_text(client, "/courses/available/?student=2")
    assert "Подходящих курсов нет" in anna


def test_available_page_empty_result_is_not_an_error(client: Client):
    response = client.get("/courses/available/?student=2&min_themes=0")
    assert response.status_code == 200
    assert "Подходящих курсов нет" in response.content.decode()


def test_available_page_unknown_student(client: Client):
    text = page_text(client, "/courses/available/?student=99")
    assert "Студент не найден." in text


@pytest.mark.parametrize(
    "query",
    [
        "student=abc",
        "student=1+OR+1%3D1",
        "student=1%3B+DROP+TABLE+users",
        "student=1&min_themes=abc",
        "student=1&min_themes=-3",
    ],
)
def test_available_page_survives_bad_parameters(client: Client, query: str):
    response = client.get("/courses/available/?" + query)
    assert response.status_code == 200
    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    assert count == 2


def test_available_form_keeps_selected_values(client: Client):
    html = client.get("/courses/available/?student=2&min_themes=3").content
    text = html.decode()
    assert re.search(r'value="2"\s+selected', text)
    assert 'value="3"' in text


def test_statistics_page_shows_aggregates(client: Client):
    text = page_text(client, "/progress/statistics/")
    assert "Курсов: 2, тем: 9" in text
    assert "минимум 4, максимум 5, в среднем 4,5" in text
    assert "Отметок о прохождении тем: 6 (с датой: 0, без даты: 6)" in text
    assert "Разработка на Python 2 4" in text
    assert "Разработка на Go 1 2" in text
    assert "Анна 2 3" in text
    assert "Студент 1 3" in text


def test_statistics_having_threshold_from_form(client: Client):
    default = page_text(client, "/progress/statistics/")
    assert "студентов: 2" in default
    assert "Нет курсов, у которых" not in default
    one = page_text(client, "/progress/statistics/?min_students=1")
    assert "студентов: 1" in one
    three = page_text(client, "/progress/statistics/?min_students=3")
    assert "Нет курсов, у которых не меньше 3 студентов." in three


@pytest.mark.parametrize("value", ["abc", "-1", ""])
def test_statistics_bad_threshold_uses_default(client: Client, value: str):
    text = page_text(client, "/progress/statistics/?min_students=" + value)
    assert 'студентов: 2' in text


def test_statistics_updates_after_marking_theme(client: Client):
    client.post("/login/", {"name": "Студент"})
    client.post("/courses/2/themes/1/complete/")
    text = page_text(client, "/progress/statistics/")
    assert "Отметок о прохождении тем: 7 (с датой: 1, без даты: 6)" in text
    assert "Разработка на Go 2 3" in text


def test_navigation_links_to_all_sections(client: Client):
    for url in ("/", "/courses/", "/progress/", "/progress/statistics/"):
        html = client.get(url).content.decode()
        for href in ("/", "/courses/", "/progress/", "/progress/statistics/"):
            assert f'href="{href}"' in html
    assert "Статистика" in client.get("/").content.decode()


def test_course_list_links_to_search_page(client: Client):
    html = client.get("/courses/").content.decode()
    assert 'href="/courses/available/"' in html


def test_my_courses_other_courses_come_from_sql(client: Client):
    client.post("/login/", {"name": "Студент"})
    text = page_text(client, "/my/")
    assert "В процессе Разработка на Python прогресс: 60%" in text
    assert "Другие курсы Разработка на Go" in text
    client.post("/courses/2/themes/1/complete/")
    assert "Других курсов нет." in page_text(client, "/my/")
