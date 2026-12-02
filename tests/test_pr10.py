"""Тесты ПР10: админ-панель, статусы, slug, GeneratedField, процессор."""

from datetime import date
from importlib import import_module

import pytest
from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import User as AuthUser
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from catalog.models import Course, Theme, make_base_slug
from progress.models import CompletedTheme, Progress

PY_SLUG = "razrabotka-na-python-1"
GO_SLUG = "razrabotka-na-go-2"


@pytest.fixture
def admin_client(client: Client) -> Client:
    admin_user = AuthUser.objects.create_superuser(
        "root", "root@example.com", "pass12345"
    )
    client.force_login(admin_user)
    return client


# ---- Django Admin ----------------------------------------------------


def test_models_are_registered_in_admin():
    for model in (User, Course, Theme, Progress):
        assert admin.site.is_registered(model)


def test_admin_names_are_russian():
    assert apps.get_app_config("catalog").verbose_name == "Каталог курсов"
    assert apps.get_app_config("accounts").verbose_name == "Студенты"
    assert admin.site.index_title == "Управление данными"


@pytest.mark.parametrize(
    "name",
    [
        "accounts_user",
        "catalog_course",
        "catalog_theme",
        "progress_progress",
    ],
)
def test_admin_changelists_open(admin_client: Client, name: str):
    response = admin_client.get(reverse(f"admin:{name}_changelist"))
    assert response.status_code == 200


def test_admin_progress_search_and_status_filter(admin_client: Client):
    url = reverse("admin:progress_progress_changelist")
    response = admin_client.get(url, {"q": "анна"})
    found = response.context["cl"].queryset
    assert sorted(p.pk for p in found) == [2, 3]
    Progress.objects.filter(pk=1).update(status="dropped")
    response = admin_client.get(url, {"status__exact": "dropped"})
    found = list(response.context["cl"].queryset)
    assert found == [Progress.objects.get(pk=1)]


def test_admin_course_has_inlines_and_site_link(admin_client: Client):
    course = Course.objects.get(pk=1)
    url = reverse("admin:catalog_course_change", args=[course.pk])
    html = admin_client.get(url).content.decode()
    assert "Прогресс студентов по курсу" in html
    assert "Темы" in html
    # Ссылка «Смотреть на сайте» ведёт через admin/r/ на адрес курса.
    assert "/admin/r/" in html
    list_html = admin_client.get(
        reverse("admin:catalog_course_changelist")
    ).content.decode()
    assert f'href="{course.get_absolute_url()}"' in list_html


def test_admin_user_shows_related_progress(admin_client: Client):
    url = reverse("admin:accounts_user_change", args=[2])
    response = admin_client.get(url)
    assert response.status_code == 200
    assert "Разработка на Go" in response.content.decode()


def test_admin_list_editable_duration_recalculates_is_long(
    admin_client: Client,
):
    url = reverse("admin:catalog_course_changelist")
    response = admin_client.get(url)
    formset = response.context["cl"].formset
    data = {
        "form-TOTAL_FORMS": "2",
        "form-INITIAL_FORMS": "2",
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
        "_save": "Сохранить",
    }
    for index, form in enumerate(formset.forms):
        data[f"form-{index}-id"] = str(form.instance.pk)
        data[f"form-{index}-duration_hours"] = "45"
    admin_client.post(url, data)
    assert list(Course.objects.values_list("is_long", flat=True)) == [
        True,
        True,
    ]


def test_admin_actions_drop_and_resume(admin_client: Client):
    url = reverse("admin:progress_progress_changelist")
    admin_client.post(
        url, {"action": "drop_progress", "_selected_action": [1, 2]}
    )
    assert Progress.objects.dropped().count() == 2
    admin_client.post(
        url, {"action": "resume_progress", "_selected_action": [1, 2]}
    )
    assert Progress.objects.dropped().count() == 0
    assert Progress.objects.active().count() == 3


def test_admin_does_not_replace_business_rule(admin_client: Client):
    """Модель, а не админ-панель, проверяет курс отмеченной темы."""
    progress = Progress.objects.get(pk=1)
    foreign = Theme.objects.get(course_id=2, number=1)
    mark = CompletedTheme(progress=progress, theme=foreign)
    with pytest.raises(Exception, match="другому курсу"):
        mark.full_clean()


# ---- статусы TextChoices и менеджер ----------------------------------


def test_status_choices_and_default():
    assert Progress.Status.values == ["active", "completed", "dropped"]
    assert Progress.Status.COMPLETED.label == "Завершено"
    progress = Progress.objects.create(
        user_id=1, course_id=2, status=Progress.Status.ACTIVE
    )
    assert progress.get_status_display() == "В процессе"


def test_queryset_methods_return_only_matching_status():
    Progress.objects.filter(pk=1).update(status=Progress.Status.DROPPED)
    Progress.objects.filter(pk=2).update(status=Progress.Status.COMPLETED)
    assert [p.pk for p in Progress.objects.active()] == [3]
    assert [p.pk for p in Progress.objects.dropped()] == [1]
    assert [p.pk for p in Progress.objects.completed()] == [2]


def test_queryset_methods_can_be_chained():
    stats = Progress.objects.active().filter(user_id=2).with_stats()
    assert {p.pk for p in stats} == {2, 3}
    assert all(hasattr(p, "percent") for p in stats)


def test_started_on_filters_by_start_date():
    assert Progress.objects.started_on(date(2026, 9, 1)).count() == 3
    assert Progress.objects.started_on(date(2000, 1, 1)).count() == 0


def test_completing_all_themes_sets_completed_status():
    progress = Progress.objects.get(pk=2)
    assert progress.status == Progress.Status.ACTIVE
    for theme in Theme.objects.filter(course_id=progress.course_id):
        progress.mark_completed(theme)
    progress.refresh_from_db()
    assert progress.status == Progress.Status.COMPLETED
    mark = progress.completed_marks.first()
    assert mark is not None
    progress.unmark_completed(mark.theme)
    progress.refresh_from_db()
    assert progress.status == Progress.Status.ACTIVE


def test_dropped_progress_keeps_record_and_resumes_on_mark():
    progress = Progress.objects.get(pk=1)
    marks_before = progress.completed_marks.count()
    progress.drop()
    assert Progress.objects.filter(pk=1).exists()
    assert progress.completed_marks.count() == marks_before
    theme = Theme.objects.filter(course_id=progress.course_id).last()
    assert theme is not None
    progress.mark_completed(theme)
    progress.refresh_from_db()
    assert progress.status != Progress.Status.DROPPED


def test_status_data_migration_marks_finished_progress():
    migration = import_module(
        "progress.migrations.0003_migrate_progress_statuses"
    )
    progress = Progress.objects.get(pk=2)
    for theme in Theme.objects.filter(course_id=progress.course_id):
        CompletedTheme.objects.get_or_create(progress=progress, theme=theme)
    Progress.objects.update(status="active")
    migration.migrate_progress_statuses(apps, None)
    assert list(
        Progress.objects.completed().values_list("pk", flat=True)
    ) == [2]
    assert Progress.objects.active().count() == 2


def test_migrations_are_applied_in_order():
    executor = MigrationExecutor(connection)
    names = {name for app, name in executor.loader.applied_migrations
             if app in ("catalog", "progress")}
    assert "0004_course_slug_unique" in names
    assert "0003_migrate_progress_statuses" in names


# ---- availability ----------------------------------------------------


def test_available_for_excludes_active_and_completed_courses():
    student = User.objects.get(pk=1)
    assert [c.pk for c in Course.objects.available_for(student)] == [2]
    progress = Progress.objects.create(user=student, course_id=2)
    assert Course.objects.available_for(student).count() == 0
    progress.drop()
    assert [c.pk for c in Course.objects.available_for(student)] == [2]


def test_available_page_uses_status(client: Client):
    url = "/courses/available/?student=1"
    assert "Разработка на Go" in client.get(url).content.decode()
    Progress.objects.create(user_id=1, course_id=2)
    assert "Разработка на Go" not in client.get(url).content.decode()
    Progress.objects.filter(user_id=1, course_id=2).update(status="dropped")
    assert "Разработка на Go" in client.get(url).content.decode()


# ---- slug и get_absolute_url -----------------------------------------


def test_slug_is_transliterated_and_unique():
    course = Course.objects.create(name="Аудитория 301")
    assert course.slug == f"auditoriia-301-{course.pk}"
    twin = Course.objects.create(name="Аудитория 301")
    assert twin.slug != course.slug
    assert make_base_slug("!!!") == "course"


def test_slug_is_kept_after_rename():
    course = Course.objects.get(pk=1)
    course.name = "Новое название"
    course.save()
    course.refresh_from_db()
    assert course.slug == PY_SLUG


def test_get_absolute_url_uses_named_route():
    course = Course.objects.get(pk=2)
    assert course.get_absolute_url() == f"/courses/{GO_SLUG}/"
    assert course.get_absolute_url() == reverse(
        "catalog:course_detail", kwargs={"slug": GO_SLUG}
    )


def test_course_page_opens_by_slug_and_missing_slug_is_404(client: Client):
    response = client.get(f"/courses/{PY_SLUG}/")
    assert response.status_code == 200
    assert response.context["course"].pk == 1
    assert client.get("/courses/no-such-course/").status_code == 404


def test_old_numeric_urls_redirect_to_slug(client: Client):
    response = client.get("/courses/1/")
    assert response.status_code == 301
    assert response["Location"] == f"/courses/{PY_SLUG}/"
    response = client.get("/courses/2/themes/3/")
    assert response["Location"] == f"/courses/{GO_SLUG}/themes/3/"
    assert client.get("/courses/999/").status_code == 404


def test_course_list_links_use_get_absolute_url(client: Client):
    html = client.get("/courses/").content.decode()
    for course in Course.objects.all():
        assert f'href="{course.get_absolute_url()}"' in html


# ---- GeneratedField --------------------------------------------------


def test_is_long_is_computed_by_database():
    assert Course.objects.get(pk=1).is_long is False
    assert Course.objects.get(pk=2).is_long is True
    course = Course.objects.get(pk=1)
    course.duration_hours = Course.LONG_COURSE_HOURS
    course.save()
    course.refresh_from_db()
    assert course.is_long is True
    course.duration_hours = Course.LONG_COURSE_HOURS - 1
    course.save()
    course.refresh_from_db()
    assert course.is_long is False


def test_is_long_is_not_editable_and_not_in_forms():
    field = Course._meta.get_field("is_long")
    assert field.editable is False  # type: ignore[attr-defined]


def test_is_long_filter_in_orm():
    assert [c.pk for c in Course.objects.filter(is_long=True)] == [2]


# ---- контекстный процессор -------------------------------------------


def test_context_processor_adds_site_data(client: Client):
    for url in ("/", "/courses/", "/progress/", "/my/"):
        response = client.get(url, follow=True)
        assert response.context["site_name"] == "Трекер обучения"
        assert response.context["courses_total"] == 2


def test_context_processor_value_shown_in_footer(client: Client):
    Course.objects.create(name="Новый курс")
    html = client.get("/").content.decode()
    assert "курсов в каталоге: 3" in html


def test_context_processor_is_registered():
    from django.conf import settings

    processors = settings.TEMPLATES[0]["OPTIONS"]["context_processors"]
    assert "homepage.context_processors.site_info" in processors


# ---- статистика по статусам ------------------------------------------


def test_statistics_counts_statuses(client: Client):
    Progress.objects.filter(pk=1).update(status="dropped")
    Progress.objects.filter(pk=2).update(status="completed")
    statuses = client.get("/progress/statistics/").context["statuses"]
    assert statuses == {
        "total": 3,
        "active": 1,
        "completed": 1,
        "dropped": 1,
    }


def test_progress_list_status_filter_with_pagination(client: Client):
    Progress.objects.update(status="dropped")
    response = client.get("/progress/?status=dropped&per_page=2&sort=student")
    assert response.context["page_obj"].paginator.count == 3
    assert "status=dropped" in response.content.decode()


def test_progress_list_unknown_status_falls_back_to_all(client: Client):
    response = client.get("/progress/?status=hack")
    assert response.context["status"] == "all"
    assert response.context["page_obj"].paginator.count == 3


# ---- число SQL-запросов (аналог проверки в Debug Toolbar) -------------


def test_progress_list_query_count_does_not_grow(client: Client):
    with CaptureQueriesContext(connection) as small:
        client.get("/progress/")
    for index in range(30):
        user = User.objects.create(
            name=f"Студент {index}", email=f"s{index}@example.com"
        )
        Progress.objects.create(user=user, course_id=1)
    with CaptureQueriesContext(connection) as large:
        client.get("/progress/?per_page=10")
    assert len(large) == len(small)


def test_progress_detail_uses_select_related(client: Client):
    with CaptureQueriesContext(connection) as queries:
        client.get("/progress/1/")
    sql = [q["sql"] for q in queries if "progress_progress" in q["sql"]]
    assert any("JOIN" in item and "accounts_user" in item for item in sql)


def test_my_courses_query_count_is_constant(client: Client):
    client.post("/login/", {"name": "Анна"})
    with CaptureQueriesContext(connection) as first:
        client.get("/my/")
    Progress.objects.filter(user_id=2).update(status="active")
    with CaptureQueriesContext(connection) as second:
        client.get("/my/")
    assert len(first) == len(second)


# ---- проверка команд управления --------------------------------------


def test_makemigrations_check_finds_nothing():
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


def test_system_check_is_clean():
    call_command("check", verbosity=0)
