"""Тесты ПР9: модели, поля, связи, ограничения и миграции."""

import subprocess
import sys
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import Field, Model, ProtectedError

from accounts.models import User
from catalog.models import Course, Theme
from homepage.models import TimeStampedModel
from progress.models import CompletedTheme, Progress

ROOT = Path(__file__).resolve().parent.parent


def test_fixture_contains_project_data():
    assert User.objects.count() == 2
    assert Course.objects.count() == 2
    assert Theme.objects.count() == 9
    assert Progress.objects.count() == 3
    assert CompletedTheme.objects.count() == 6


def test_models_have_auto_primary_key_and_str():
    user = User.objects.get(name="Анна")
    course = Course.objects.get(pk=1)
    theme = Theme.objects.get(course=course, number=2)
    progress = Progress.objects.get(pk=3)
    assert user.pk == 2
    assert str(user) == "Анна"
    assert str(course) == "Разработка на Python"
    assert str(theme) == "2. Условные операторы"
    assert str(progress) == "Анна – Разработка на Python"


def field_of(model: type[Model], name: str) -> "Field[Any, Any]":
    """Поле модели по имени (с проверкой типа для анализатора кода)."""
    field = model._meta.get_field(name)
    assert isinstance(field, Field)
    return field


def test_field_types_and_options():
    assert field_of(User, "name").unique
    assert field_of(User, "email").unique
    assert field_of(User, "email").get_internal_type() == "CharField"
    theme_content = field_of(Theme, "content")
    assert theme_content.get_internal_type() == "TextField"
    assert theme_content.blank is True
    assert theme_content.default == ""
    mark_date = field_of(CompletedTheme, "completed_at")
    assert mark_date.null is True and mark_date.blank is True
    assert mark_date.get_internal_type() == "DateField"


def test_abstract_model_adds_timestamps_to_four_models():
    assert TimeStampedModel._meta.abstract is True
    for model in (User, Course, Theme, Progress):
        names = {field.name for field in model._meta.get_fields()}
        assert {"created_at", "updated_at"} <= names
    assert "created_at" not in {
        field.name for field in CompletedTheme._meta.get_fields()
    }


def test_updated_at_changes_on_save_and_created_at_does_not():
    course = Course.objects.get(pk=1)
    created = course.created_at
    updated = course.updated_at
    course.name = "Python (новое название)"
    course.save()
    course.refresh_from_db()
    assert course.created_at == created
    assert course.updated_at > updated


def test_foreign_key_forward_and_reverse_access():
    theme = Theme.objects.get(pk=1)
    assert theme.course.name == "Разработка на Python"
    course = Course.objects.get(pk=1)
    assert course.themes.count() == 5
    user = User.objects.get(pk=2)
    assert user.progresses.count() == 2
    assert course.progresses.count() == 2
    progress = Progress.objects.get(pk=1)
    assert progress.completed_marks.count() == 3


def test_many_to_many_through_model():
    progress = Progress.objects.get(pk=1)
    names = list(
        progress.completed_themes.order_by("number").values_list(
            "name", flat=True
        )
    )
    assert names == ["Переменные", "Условные операторы", "Циклы"]
    theme = Theme.objects.get(pk=1)
    assert theme.completed_in.count() == 2


def test_related_name_is_the_only_reverse_accessor():
    course = Course.objects.get(pk=1)
    assert not hasattr(course, "theme_set")
    assert not hasattr(course, "progress_set")


def test_unique_constraints_are_enforced():
    with pytest.raises(IntegrityError), transaction.atomic():
        Progress.objects.create(user_id=1, course_id=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Theme.objects.create(course_id=1, number=1, name="Дубль")
    with pytest.raises(IntegrityError), transaction.atomic():
        CompletedTheme.objects.create(progress_id=1, theme_id=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(name="Анна", email="other@example.com")


def test_same_theme_number_is_allowed_in_other_course():
    assert Theme.objects.filter(number=1).count() == 2


def test_required_fields_are_validated():
    user = User(name="", email="not-an-email")
    with pytest.raises(ValidationError) as error:
        user.full_clean()
    assert {"name", "email"} <= set(error.value.message_dict)


def test_create_update_delete_cycle():
    student = User.objects.create(name="Пётр", email="petr@example.com")
    assert User.objects.filter(pk=student.pk).exists()
    student.email = "new@example.com"
    student.save()
    assert User.objects.get(pk=student.pk).email == "new@example.com"
    student.delete()
    assert not User.objects.filter(pk=student.pk).exists()


def test_changed_object_is_not_saved_until_save():
    student = User.objects.get(pk=1)
    student.name = "Изменено в памяти"
    assert User.objects.get(pk=1).name == "Студент"
    student.save()
    assert User.objects.get(pk=1).name == "Изменено в памяти"


def test_delete_is_protected_by_on_delete_protect():
    with pytest.raises(ProtectedError):
        User.objects.get(pk=1).delete()
    with pytest.raises(ProtectedError):
        Course.objects.get(pk=1).delete()
    with pytest.raises(ProtectedError):
        Theme.objects.get(pk=1).delete()


def test_delete_cascades_to_marks_and_course_themes():
    progress = Progress.objects.get(pk=1)
    progress.delete()
    assert not CompletedTheme.objects.filter(progress_id=1).exists()
    empty = Course.objects.create(name="Пустой")
    Theme.objects.create(course=empty, number=1, name="Тема")
    empty.delete()
    assert not Theme.objects.filter(name="Тема").exists()


def test_mark_completed_and_unmark():
    progress = Progress.objects.get(pk=1)
    theme = Theme.objects.get(course_id=1, number=4)
    mark, created = progress.mark_completed(theme, date(2026, 11, 1))
    assert created and mark.completed_at == date(2026, 11, 1)
    again, created_again = progress.mark_completed(theme, date(2026, 11, 2))
    assert not created_again
    assert again.pk == mark.pk and again.completed_at == date(2026, 11, 1)
    assert progress.unmark_completed(theme) is True
    assert progress.unmark_completed(theme) is False


def test_mark_completed_rejects_theme_of_other_course():
    progress = Progress.objects.get(pk=1)
    foreign = Theme.objects.get(course_id=2, number=1)
    with pytest.raises(ValueError):
        progress.mark_completed(foreign)
    mark = CompletedTheme(progress=progress, theme=foreign)
    with pytest.raises(ValidationError):
        mark.clean()


def test_migrations_are_created_and_in_sync_with_models():
    out = StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=out)
    assert "No changes detected" in out.getvalue()
    for app in ("accounts", "catalog", "progress"):
        out = StringIO()
        call_command("showmigrations", app, stdout=out)
        assert "[X] 0001_initial" in out.getvalue()


def test_sqlmigrate_shows_sql_for_migration():
    # sqlmigrate нельзя запускать внутри тестовой транзакции SQLite,
    # поэтому команда выполняется отдельным процессом.
    result = subprocess.run(
        [sys.executable, "manage.py", "sqlmigrate", "catalog", "0001"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert 'CREATE TABLE "catalog_course"' in result.stdout
    assert 'CREATE TABLE "catalog_theme"' in result.stdout
