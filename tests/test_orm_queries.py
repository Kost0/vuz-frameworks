"""Тесты ПР9: ORM-запросы – фильтры, поиск, сортировка, агрегаты."""

from datetime import date

import pytest
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Avg, Count, F, Max, Min, Q, Sum
from django.test import Client
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from catalog.models import Course, Theme, annotate_counts
from homepage.data import get_totals
from progress.models import CompletedTheme, Progress
from slugs import PY_URL


@pytest.fixture
def client() -> Client:
    return Client()


# --- получение данных ---


def test_all_and_get():
    assert Course.objects.count() == 2
    assert Course.objects.get(pk=2).name == "Разработка на Go"
    with pytest.raises(Course.DoesNotExist):
        Course.objects.get(pk=999)


def test_get_with_several_matches_raises_error():
    with pytest.raises(Theme.MultipleObjectsReturned):
        Theme.objects.get(number=1)


# --- фильтрация и исключение ---


def test_filter_by_one_and_several_conditions():
    assert Progress.objects.filter(user_id=2).count() == 2
    one = Theme.objects.filter(course_id=1, number__gte=4)
    assert [t.name for t in one.order_by("number")] == [
        "Функции",
        "Списки и словари",
    ]


def test_filter_by_related_model_field():
    names = Progress.objects.filter(course__name__icontains="go")
    assert [p.user.name for p in names] == ["Анна"]
    by_student = Progress.objects.filter(user__name="Анна")
    assert by_student.count() == 2


def test_filter_through_reverse_relation():
    done = Theme.objects.filter(completed_marks__progress__user_id=1)
    assert done.count() == 3


def test_exclude_removes_records():
    not_anna = Progress.objects.exclude(user__name="Анна")
    assert [p.pk for p in not_anna] == [1]
    courses = Course.objects.exclude(progresses__user_id=1)
    assert [c.name for c in courses] == ["Разработка на Go"]


def test_exclude_keeps_objects_without_related_records():
    Course.objects.create(name="Без студентов")
    names = Course.objects.exclude(progresses__user_id=2)
    assert [c.name for c in names] == ["Без студентов"]


# --- поиск (в том числе кириллица без учёта регистра) ---


@pytest.mark.parametrize(
    "text", ["анна", "АННА", "Анна", "нна", "аНнА"]
)
def test_cyrillic_search_ignores_case(text: str):
    assert User.objects.filter(name__icontains=text).count() == 1


def test_iexact_and_istartswith_for_cyrillic():
    assert User.objects.filter(name__iexact="студент").count() == 1
    assert Course.objects.filter(name__istartswith="РАЗРАБОТКА").count() == 2
    assert Course.objects.filter(name__istartswith="python").count() == 0


def test_like_wildcards_are_escaped():
    assert Course.objects.filter(name__icontains="%").count() == 0
    assert Course.objects.filter(name__icontains="_").count() == 0


def test_search_in_several_fields_with_q():
    found = Progress.objects.filter(
        Q(user__name__icontains="студент")
        | Q(course__name__icontains="go")
    )
    assert sorted(p.pk for p in found) == [1, 2]


def test_course_search_by_name_or_theme_name():
    assert Course.objects.search("go").count() == 1
    assert Course.objects.search("ПЕРЕМЕННЫЕ").count() == 1
    assert Course.objects.search("разработка").count() == 2
    assert Course.objects.search("такого нет").count() == 0


def test_course_search_keeps_counts_of_all_themes():
    courses = annotate_counts(Course.objects.search("переменные"))
    row = courses.values("themes_count", "students_count").get()
    assert row == {"themes_count": 5, "students_count": 2}


# --- сортировка ---


def test_order_by_one_field_and_reverse():
    names = list(Course.objects.order_by(
        "name").values_list("name", flat=True))
    assert names == ["Разработка на Go", "Разработка на Python"]
    reverse = Course.objects.order_by("-name").values_list("name", flat=True)
    assert list(reverse) == names[::-1]


def test_order_by_several_fields_and_related_field():
    ordered = Progress.objects.order_by("user__name", "-course__name")
    assert [p.pk for p in ordered] == [3, 2, 1]


# --- связанные объекты ---


def test_select_related_loads_related_objects_with_one_query():
    with CaptureQueriesContext(connection) as lazy:
        for progress in Progress.objects.all():
            _ = progress.user.name, progress.course.name
    with CaptureQueriesContext(connection) as eager:
        for progress in Progress.objects.select_related("user", "course"):
            _ = progress.user.name, progress.course.name
    assert len(lazy) == 1 + 3 + 3
    assert len(eager) == 1
    assert "JOIN" in eager.captured_queries[0]["sql"]


def test_prefetch_related_uses_two_queries():
    with CaptureQueriesContext(connection) as queries:
        for course in Course.objects.prefetch_related("themes"):
            _ = [theme.name for theme in course.themes.all()]
    assert len(queries) == 2


def test_values_returns_dicts_and_f_renames_related_fields():
    rows = list(
        Progress.objects.annotate(
            user_name=F("user__name"), course_name=F("course__name")
        )
        .order_by("id")
        .values("id", "user_name", "course_name")
    )
    assert rows[0] == {
        "id": 1,
        "user_name": "Студент",
        "course_name": "Разработка на Python",
    }
    assert len(rows) == 3


def test_values_does_not_need_select_related():
    with CaptureQueriesContext(connection) as queries:
        list(
            Progress.objects.annotate(user_name=F("user__name")).values(
                "id", "user_name"
            )
        )
    assert len(queries) == 1


# --- агрегирование и аннотирование ---


def test_aggregate_functions():
    result = Course.objects.annotate(n=Count("themes")).aggregate(
        low=Min("n"), high=Max("n"), mean=Avg("n"), total=Sum("n")
    )
    assert result == {"low": 4, "high": 5, "mean": 4.5, "total": 9}


def test_aggregate_over_empty_table_gives_none():
    CompletedTheme.objects.all().delete()
    Progress.objects.all().delete()
    Course.objects.all().delete()
    assert Course.objects.aggregate(mean=Avg("pk")) == {"mean": None}
    assert get_totals()["courses_count"] == 0


def test_count_ignores_null_values():
    result = CompletedTheme.objects.aggregate(
        total=Count("pk"), dated=Count("completed_at")
    )
    assert result == {"total": 6, "dated": 0}
    progress = Progress.objects.get(pk=2)
    progress.mark_completed(
        Theme.objects.get(course_id=2, number=3), date(2026, 11, 1)
    )
    again = CompletedTheme.objects.aggregate(dated=Count("completed_at"))
    assert again == {"dated": 1}


def test_annotate_group_counts_keep_courses_without_students():
    Course.objects.create(name="Новый")
    rows = list(
        Course.objects.annotate(
            students_count=Count("progresses", distinct=True)
        )
        .order_by("-students_count", "name")
        .values_list("name", "students_count")
    )
    assert rows == [
        ("Разработка на Python", 2),
        ("Разработка на Go", 1),
        ("Новый", 0),
    ]


def test_filter_on_aggregate_works_like_having():
    popular = Course.objects.annotate(n=Count("progresses")).filter(n__gte=2)
    assert [c.name for c in popular] == ["Разработка на Python"]


def test_percent_annotation_matches_expected_values():
    rows = Progress.objects.with_stats().order_by("id")
    values = [
        (r["themes_count"], r["completed_count"], r["percent"])
        for r in rows.values("themes_count", "completed_count", "percent")
    ]
    assert values == [(5, 3, 60.0), (4, 2, 50.0), (5, 1, 20.0)]


def test_percent_is_zero_for_course_without_themes():
    empty = Course.objects.create(name="Пустой курс")
    progress = Progress.objects.create(user_id=1, course=empty)
    row = Progress.objects.with_stats().filter(pk=progress.pk).values(
        "themes_count", "percent"
    ).get()
    assert row == {"themes_count": 0, "percent": 0.0}


def test_not_started_by_includes_course_counts():
    rows = Course.objects.not_started_by(User.objects.get(pk=1)).values(
        "name", "themes_count"
    )
    assert list(rows) == [{"name": "Разработка на Go", "themes_count": 4}]
    assert Course.objects.not_started_by(User.objects.get(pk=2)).count() == 0


def test_exists_annotation_marks_completed_themes(client: Client):
    client.post("/login/", {"name": "Студент"})
    themes = client.get(PY_URL).context["themes"]
    assert [t.completed for t in themes] == [True, True, True, False, False]


# --- ограничение выборки и пагинация ---


def test_slice_limits_number_of_records():
    assert Course.objects.order_by("-id")[:1].count() == 1
    first = Theme.objects.order_by("id")[2:4]
    assert [t.pk for t in first] == [3, 4]


def test_paginator_splits_queryset_into_pages():
    paginator = Paginator(Progress.objects.order_by("id"), 2)
    assert paginator.num_pages == 2
    assert [p.pk for p in paginator.get_page(1)] == [1, 2]
    assert [p.pk for p in paginator.get_page(2)] == [3]
    assert paginator.get_page("abc").number == 1
    assert paginator.get_page(99).number == 2


# --- страницы: фильтры, сортировка, пагинация ---


def row_names(client: Client, url: str) -> list[str]:
    rows = client.get(url).context["progresses"]
    return [f'{r["user_name"]}: {r["course_name"]}' for r in rows]


def test_progress_list_default_order_and_page_size(client: Client):
    assert row_names(client, "/progress/") == [
        "Студент: Разработка на Python",
        "Анна: Разработка на Go",
        "Анна: Разработка на Python",
    ]


def test_progress_list_filters(client: Client):
    assert len(row_names(client, "/progress/?student=2")) == 2
    assert len(row_names(client, "/progress/?course=2")) == 1
    assert row_names(client, "/progress/?student=2&course=1") == [
        "Анна: Разработка на Python"
    ]
    assert row_names(client, "/progress/?q=студент") == [
        "Студент: Разработка на Python"
    ]
    assert len(row_names(client, "/progress/?q=разработка")) == 3


def test_progress_list_status_filter(client: Client):
    assert row_names(client, "/progress/?status=completed") == []
    assert len(row_names(client, "/progress/?status=active")) == 3
    progress = Progress.objects.get(pk=2)
    for number in (3, 4):
        progress.mark_completed(Theme.objects.get(course_id=2, number=number))
    assert row_names(client, "/progress/?status=completed") == [
        "Анна: Разработка на Go"
    ]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("student", [2, 3]),
        ("course", [2, 1]),
        ("percent", [1, 2]),
        ("percent_asc", [3, 2]),
    ],
)
def test_progress_list_sorting(client: Client, sort: str, expected: list):
    rows = client.get(f"/progress/?sort={sort}&per_page=2").context[
        "progresses"
    ]
    assert [r["id"] for r in rows] == expected


def test_sort_by_student_orders_by_name(client: Client):
    names = row_names(client, "/progress/?sort=student")
    assert names[0].startswith("Анна")
    assert names[-1].startswith("Студент")


@pytest.mark.parametrize(
    "sort", ["unknown", "user__email", "-id", "id; DROP TABLE x", ""]
)
def test_unknown_sort_falls_back_to_default(client: Client, sort: str):
    response = client.get("/progress/", {"sort": sort})
    assert response.status_code == 200
    assert response.context["sort"] == "id"
    assert [r["id"] for r in response.context["progresses"]] == [1, 2, 3]


def test_pagination_pages_and_querystring(client: Client):
    response = client.get("/progress/?per_page=2&sort=course&q=разработка")
    assert len(response.context["progresses"]) == 2
    html = response.content.decode()
    assert "page=2" in html
    assert "per_page=2" in html and "sort=course" in html
    assert "q=%D1%80" in html
    second = client.get("/progress/?per_page=2&sort=course&page=2")
    assert len(second.context["progresses"]) == 1
    assert second.context["page_obj"].number == 2
    assert "page=1" in second.content.decode()


def test_no_navigation_when_one_page(client: Client):
    html = client.get("/progress/").content.decode()
    assert "pagination" not in html


@pytest.mark.parametrize("page", ["abc", "0", "-5", "999", ""])
def test_bad_page_number_does_not_fail(client: Client, page: str):
    response = client.get("/progress/", {"page": page, "per_page": 2})
    assert response.status_code == 200
    assert len(response.context["progresses"]) >= 1


@pytest.mark.parametrize("per_page", ["abc", "0", "1000", "-1", ""])
def test_bad_per_page_uses_default(client: Client, per_page: str):
    response = client.get("/progress/", {"per_page": per_page})
    assert response.context["per_page"] == 5


def test_bad_filters_show_error_and_are_ignored(client: Client):
    response = client.get("/progress/?student=abc&course=x")
    assert response.status_code == 200
    assert set(response.context["form"].errors) == {"student", "course"}
    assert "Проверьте параметры фильтрации" in response.content.decode()
    assert len(response.context["progresses"]) == 3


def test_filter_with_unknown_student_gives_empty_page(client: Client):
    # Несуществующий студент не проходит проверку ModelChoiceField:
    # форма показывает ошибку, а фильтр по такому значению не применяется.
    response = client.get("/progress/?student=999")
    assert response.status_code == 200
    assert "student" in response.context["form"].errors
    assert len(response.context["progresses"]) == 3


def test_huge_numbers_do_not_break_pages(client: Client):
    huge = "9" * 30
    for url in (
        f"/progress/?student={huge}",
        f"/courses/available/?student={huge}",
        f"/courses/available/?student=1&min_themes={huge}",
        f"/progress/statistics/?min_students={huge}",
        f"/courses/{huge}/",
    ):
        assert client.get(url).status_code in (200, 404), url


def test_form_keeps_selected_values(client: Client):
    html = client.get(
        "/progress/?student=2&course=1&status=active").content
    text = html.decode()
    assert "selected" in text
    assert 'value="2"' in text


def test_course_list_search_form(client: Client):
    response = client.get("/courses/?q=go")
    assert [c.name for c in response.context["courses"]] == [
        "Разработка на Go"
    ]
    assert 'value="go"' in response.content.decode()
    assert "Курсы не найдены." in client.get(
        "/courses/?q=zzz").content.decode()


def test_course_list_shows_courses_without_themes_and_students(
    client: Client,
):
    Course.objects.create(name="Пустой")
    html = client.get("/courses/").content.decode()
    assert "Пустой" in html
    assert "Тем в курсе: 0" in html and "Студентов: 0" in html


def test_login_ignores_case_and_spaces(client: Client):
    response = client.post("/login/", {"name": "  аННа "})
    assert response.status_code == 302
    assert client.session["user_id"] == 2


def test_missing_objects_use_get_object_or_404(client: Client):
    assert client.get("/courses/999/").status_code == 404
    assert client.get("/progress/999/").status_code == 404
    assert client.get(f"{PY_URL}themes/999/").status_code == 404


def test_detail_pages_use_few_queries(client: Client):
    with CaptureQueriesContext(connection) as queries:
        client.get("/progress/1/")
    sql = " ".join(q["sql"] for q in queries.captured_queries)
    assert sql.count('FROM "accounts_user"') <= 2
    assert len(queries) <= 6
