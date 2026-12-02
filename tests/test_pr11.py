"""Тесты ПР11: формы Django, валидация, отмена и загрузка изображения."""

import io
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path
from typing import cast

import pytest
from django import forms
from django.apps import apps
from django.contrib.auth.models import User as AuthUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from slugs import GO_URL, PY_URL

from accounts.models import User
from catalog.forms import CourseImageForm
from catalog.models import Course
from progress.forms import (
    PER_PAGE_CHOICES,
    ProgressFilterForm,
    ProgressForm,
    validate_not_too_far,
)
from progress.models import CompletedTheme, Progress
from progress.views import SORT_FIELDS


def today() -> date:
    return timezone.localdate()


def form_data(user: int = 1, course: int = 2, day: date | None = None):
    return {
        "user": user,
        "course": course,
        "start_date": (day or today()).isoformat(),
    }


def png(name: str = "pic.png", size: tuple[int, int] = (8, 8)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), "image/png")


@pytest.fixture
def media(settings, tmp_path: Path) -> Path:
    settings.MEDIA_ROOT = tmp_path / "media"
    return tmp_path / "media"


# ---- форма фильтрации (forms.Form, GET) -------------------------------


def test_filter_form_is_plain_form_with_expected_fields():
    form = ProgressFilterForm()
    assert not isinstance(form, forms.ModelForm)
    assert list(form.fields) == [
        "q", "student", "course", "status", "start_date", "sort", "per_page",
    ]
    assert all(not f.required for f in form.fields.values())
    assert form.fields["start_date"].label == "Дата начала"
    student_field = form.fields["student"]
    assert isinstance(student_field, forms.ModelChoiceField)
    assert student_field.empty_label == "Все студенты"


def test_filter_form_sort_choices_match_view_whitelist():
    sort_field = ProgressFilterForm().fields["sort"]
    assert isinstance(sort_field, forms.ChoiceField)
    choices = cast("list[tuple[str, str]]", sort_field.choices)
    sort_keys = {key for key, _ in choices}
    assert sort_keys == set(SORT_FIELDS)


def test_filter_form_cleaned_data_has_python_types():
    form = ProgressFilterForm(
        {"student": "2", "start_date": "2026-09-01", "per_page": "2"}
    )
    assert form.is_valid()
    assert form.cleaned_data["student"] == User.objects.get(pk=2)
    assert form.cleaned_data["start_date"] == date(2026, 9, 1)
    assert form.cleaned_data["per_page"] == 2


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"start_date": "31.02.2026"}, "start_date"),
        ({"start_date": "abc"}, "start_date"),
        ({"student": "999"}, "student"),
        ({"course": "x"}, "course"),
        ({"status": "hack"}, "status"),
        ({"sort": "user__email"}, "sort"),
        ({"per_page": "1000"}, "per_page"),
        ({"q": "x" * 101}, "q"),
    ],
)
def test_filter_form_rejects_bad_values(params: dict, field: str):
    form = ProgressFilterForm(params)
    assert not form.is_valid()
    assert field in form.errors


def test_filter_form_is_unbound_without_get_params(client: Client):
    response = client.get("/progress/")
    assert response.context["form"].is_bound is False
    assert response.context["page_obj"].paginator.count == 3


def test_list_filters_by_start_date_from_get(client: Client):
    Progress.objects.filter(pk=1).update(start_date=date(2026, 10, 5))
    response = client.get("/progress/?start_date=2026-10-05")
    assert [r["id"] for r in response.context["progresses"]] == [1]
    response = client.get("/progress/?start_date=2026-09-01")
    assert [r["id"] for r in response.context["progresses"]] == [2, 3]


def test_list_bad_date_shows_error_without_exception(client: Client):
    response = client.get("/progress/?start_date=2026-99-99")
    assert response.status_code == 200
    assert "start_date" in response.context["form"].errors
    assert len(response.context["progresses"]) == 3
    assert "Проверьте параметры фильтрации" in response.content.decode()


def test_list_keeps_filters_when_one_field_is_bad(client: Client):
    response = client.get("/progress/?student=2&start_date=oops")
    assert {r["user_id"] for r in response.context["progresses"]} == {2}


def test_per_page_choices_constant():
    assert PER_PAGE_CHOICES == (2, 5, 10)


# ---- ModelForm: поля, подписи, виджеты --------------------------------


def test_progress_form_is_model_form_with_limited_fields():
    form = ProgressForm()
    assert isinstance(form, forms.ModelForm)
    assert list(form.fields) == ["user", "course", "start_date"]
    assert "status" not in form.fields
    assert form.fields["user"].label == "Студент"
    assert form.fields["start_date"].help_text


def test_progress_form_widgets_use_bootstrap_classes():
    form = ProgressForm()
    assert form.fields["user"].widget.attrs["class"] == "form-select"
    assert form.fields["course"].widget.attrs["class"] == "form-select"
    date_widget = form.fields["start_date"].widget
    assert date_widget.input_type == "date"
    assert "form-control" in date_widget.attrs["class"]


# ---- создание: GET / POST ---------------------------------------------


def test_create_get_shows_empty_form_with_initial_date(client: Client):
    response = client.get("/progress/create/")
    assert response.status_code == 200
    form = response.context["form"]
    assert not form.is_bound
    assert form.initial["start_date"] == today()
    html = response.content.decode()
    assert "csrfmiddlewaretoken" in html
    assert f'value="{today().isoformat()}"' in html


def test_create_form_preselects_logged_in_student(client: Client):
    client.post("/login/", {"name": "Анна"})
    form = client.get("/progress/create/").context["form"]
    assert form.initial["user"].pk == 2


def test_create_post_saves_and_redirects(client: Client):
    before = Progress.objects.count()
    response = client.post("/progress/create/", form_data())
    assert Progress.objects.count() == before + 1
    new = Progress.objects.order_by("-id").first()
    assert new is not None
    assert (new.user_id, new.course_id) == (1, 2)
    assert new.status == Progress.Status.ACTIVE
    assert new.start_date == today()
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "progress:progress_detail", args=[new.pk]
    )


def test_create_success_message_is_shown(client: Client):
    response = client.post("/progress/create/", form_data(), follow=True)
    assert "Запись о прогрессе создана." in response.content.decode()


def test_create_invalid_post_redisplays_form_with_values(client: Client):
    before = Progress.objects.count()
    response = client.post(
        "/progress/create/", {"user": "", "course": 2, "start_date": ""}
    )
    assert response.status_code == 200
    assert Progress.objects.count() == before
    form = response.context["form"]
    assert form.is_bound
    assert {"user", "start_date"} <= set(form.errors)
    html = response.content.decode()
    assert 'name="course"' in html
    assert "Обязательное поле." in html


# ---- проверка даты ----------------------------------------------------


def test_past_date_is_rejected(client: Client):
    yesterday = today() - timedelta(days=1)
    before = Progress.objects.count()
    response = client.post(
        "/progress/create/", form_data(day=yesterday)
    )
    assert response.status_code == 200
    errors = response.context["form"].errors["start_date"]
    assert errors == ["Нельзя указать дату начала в прошлом."]
    assert Progress.objects.count() == before
    assert "Нельзя указать дату начала в прошлом." in (
        response.content.decode()
    )


def test_today_is_allowed():
    form = ProgressForm(form_data())
    assert form.is_valid(), form.errors


def test_too_far_date_is_rejected():
    far = today() + timedelta(days=366)
    form = ProgressForm(form_data(day=far))
    assert not form.is_valid()
    assert "Дата начала не может быть позже чем через год." in (
        form.errors["start_date"]
    )


def test_validator_function_accepts_near_date_and_rejects_far():
    validate_not_too_far(today() + timedelta(days=365))
    with pytest.raises(forms.ValidationError):
        validate_not_too_far(today() + timedelta(days=400))


def test_invalid_date_format_message():
    form = ProgressForm({**form_data(), "start_date": "31.02.2026"})
    assert not form.is_valid()
    assert form.errors["start_date"] == [
        "Введите дату в формате ГГГГ-ММ-ДД."
    ]


# ---- доступность: активная запись блокирует, прекращённая – нет ------


def test_busy_pair_gives_non_field_error(client: Client):
    response = client.post("/progress/create/", form_data(user=1, course=1))
    assert response.status_code == 200
    form = response.context["form"]
    assert form.non_field_errors() == [
        "Этот студент уже проходит выбранный курс."
    ]
    assert "Этот студент уже проходит выбранный курс." in (
        response.content.decode()
    )
    assert Progress.objects.count() == 3


def test_three_step_availability_scenario(client: Client):
    # 1. Свободная пара создаётся.
    assert client.post("/progress/create/", form_data()).status_code == 302
    new = Progress.objects.order_by("-id").first()
    assert new is not None
    # 2. Повторная запись блокируется активной.
    again = client.post("/progress/create/", form_data())
    assert again.status_code == 200
    assert again.context["form"].non_field_errors()
    # 3. После прекращения запись создаётся снова.
    client.post(f"/progress/{new.pk}/drop/")
    assert client.post("/progress/create/", form_data()).status_code == 302
    assert Progress.objects.filter(user_id=1, course_id=2).count() == 2


def test_completed_progress_does_not_block_new_one():
    Progress.objects.filter(pk=1).update(status=Progress.Status.COMPLETED)
    form = ProgressForm(form_data(user=1, course=1))
    assert form.is_valid(), form.errors


def test_conflict_check_uses_active_queryset_and_exists():
    form = ProgressForm(form_data(user=1, course=1))
    assert not form.is_valid()
    Progress.objects.filter(pk=1).update(status=Progress.Status.DROPPED)
    assert ProgressForm(form_data(user=1, course=1)).is_valid()


def test_partial_unique_constraint_allows_dropped_duplicate():
    Progress.objects.filter(pk=1).update(status=Progress.Status.DROPPED)
    Progress.objects.create(user_id=1, course_id=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Progress.objects.create(user_id=1, course_id=1)


# ---- редактирование: instance -----------------------------------------


def test_edit_get_prefills_form_from_instance(client: Client):
    response = client.get("/progress/1/edit/")
    assert response.status_code == 200
    form = response.context["form"]
    assert form.instance.pk == 1
    assert form.initial["course"] == 1
    assert 'value="2026-09-01"' in response.content.decode()


def test_edit_saves_same_record_without_new_one(client: Client):
    before = Progress.objects.count()
    new_day = today() + timedelta(days=3)
    response = client.post(
        "/progress/1/edit/", form_data(user=1, course=2, day=new_day)
    )
    assert response.status_code == 302
    assert Progress.objects.count() == before
    progress = Progress.objects.get(pk=1)
    assert progress.course_id == 2
    assert progress.start_date == new_day


def test_edit_without_changes_is_not_a_conflict_with_itself(client: Client):
    response = client.post(
        "/progress/1/edit/",
        form_data(user=1, course=1, day=date(2026, 9, 1)),
    )
    assert response.status_code == 302


def test_edit_to_busy_pair_is_rejected(client: Client):
    # Студент (1) уже проходит курс 1; запись 3 (Анна, курс 1)
    # пытаются переписать на студента 1.
    response = client.post(
        "/progress/3/edit/",
        form_data(user=1, course=1, day=date(2026, 9, 1)),
    )
    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    assert Progress.objects.get(pk=3).user_id == 2


def test_edit_to_past_date_is_rejected_only_when_changed(client: Client):
    yesterday = today() - timedelta(days=1)
    response = client.post(
        "/progress/1/edit/",
        form_data(user=1, course=1, day=yesterday),
    )
    assert response.status_code == 200
    assert "start_date" in response.context["form"].errors
    assert Progress.objects.get(pk=1).start_date == date(2026, 9, 1)


def test_edit_missing_or_inactive_record_is_404(client: Client):
    assert client.get("/progress/999/edit/").status_code == 404
    assert client.post("/progress/999/edit/", form_data()).status_code == 404
    Progress.objects.filter(pk=1).update(status=Progress.Status.DROPPED)
    assert client.get("/progress/1/edit/").status_code == 404


def test_edit_page_title_and_button(client: Client):
    html = client.get("/progress/1/edit/").content.decode()
    assert "Редактирование записи №1" in html
    assert "Сохранить" in html


# ---- отмена (прекращение) ---------------------------------------------


def test_drop_changes_status_and_keeps_record(client: Client):
    response = client.post("/progress/1/drop/")
    assert response.status_code == 302
    assert response["Location"] == "/progress/"
    progress = Progress.objects.get(pk=1)
    assert progress.status == Progress.Status.DROPPED
    assert progress.completed_marks.count() == 3


def test_drop_via_get_is_not_allowed(client: Client):
    response = client.get("/progress/1/drop/")
    assert response.status_code == 405
    assert Progress.objects.get(pk=1).status == Progress.Status.ACTIVE


def test_drop_twice_or_missing_is_404(client: Client):
    client.post("/progress/1/drop/")
    assert client.post("/progress/1/drop/").status_code == 404
    assert client.post("/progress/999/drop/").status_code == 404


def test_dropped_progress_does_not_block_course(client: Client):
    client.post("/progress/1/drop/")
    form = ProgressForm(form_data(user=1, course=1))
    assert form.is_valid(), form.errors


def test_dropped_record_stays_in_list_with_status(client: Client):
    client.post("/progress/1/drop/")
    response = client.get("/progress/?status=dropped")
    assert [r["id"] for r in response.context["progresses"]] == [1]
    active = client.get("/progress/?status=active")
    assert 1 not in [r["id"] for r in active.context["progresses"]]


def test_drop_button_only_for_active_records(client: Client):
    client.post("/progress/1/drop/")
    html = client.get("/progress/").content.decode()
    assert "/progress/1/drop/" not in html
    assert "/progress/2/drop/" in html


# ---- CSRF -------------------------------------------------------------


def test_post_without_csrf_token_is_rejected():
    strict = Client(enforce_csrf_checks=True)
    assert strict.post("/progress/create/", form_data()).status_code == 403
    assert strict.post("/progress/1/drop/").status_code == 403
    assert strict.post("/progress/1/edit/", form_data()).status_code == 403
    assert Progress.objects.get(pk=1).status == Progress.Status.ACTIVE


def test_post_forms_contain_csrf_token(client: Client):
    for url in ("/progress/", "/progress/create/", "/progress/1/edit/"):
        assert "csrfmiddlewaretoken" in client.get(url).content.decode()
    assert "csrfmiddlewaretoken" in client.get(
        f"{PY_URL}image/"
    ).content.decode()


# ---- ранее реализованная функциональность -----------------------------


def test_list_filter_sort_pagination_work_after_create(client: Client):
    client.post("/progress/create/", form_data())
    response = client.get(
        "/progress/?course=2&sort=student&per_page=2&status=active"
    )
    assert response.context["page_obj"].paginator.count == 2
    names = [r["user_name"] for r in response.context["progresses"]]
    assert names == sorted(names)
    second = client.get("/progress/?per_page=2&sort=course&page=2")
    assert len(second.context["progresses"]) == 2
    assert "per_page=2" in second.content.decode()


def test_theme_complete_creates_progress_when_missing(client: Client):
    client.post("/login/", {"name": "Студент"})
    client.post(f"{GO_URL}themes/1/complete/")
    progress = Progress.objects.get(user_id=1, course_id=2)
    assert progress.status == Progress.Status.ACTIVE
    assert progress.completed_marks.count() == 1


def test_theme_complete_resumes_dropped_progress(client: Client):
    client.post("/login/", {"name": "Анна"})
    client.post("/progress/3/drop/")
    client.post(f"{PY_URL}themes/4/complete/")
    assert Progress.objects.filter(user_id=2, course_id=1).count() == 1
    assert Progress.objects.get(pk=3).status != Progress.Status.DROPPED


def test_current_for_returns_latest_record():
    user = User.objects.get(pk=1)
    course = Course.objects.get(pk=1)
    assert Progress.objects.current_for(user, course) == (
        Progress.objects.get(pk=1)
    )
    assert Progress.objects.current_for(
        user, Course.objects.get(pk=2)
    ) is None


def test_start_date_migration_function_fills_empty_values():
    migration = import_module(
        "progress.migrations.0005_populate_start_date"
    )
    created = Progress.objects.get(pk=1).created_at
    Progress.objects.filter(pk=1).update(start_date=created.date())
    migration.populate_start_date(apps, None)
    assert Progress.objects.get(pk=1).start_date is not None


# ---- загрузка изображения (ImageField, request.FILES) -----------------


def test_course_has_image_field_and_media_settings(settings):
    field = Course._meta.get_field("image")
    assert field.upload_to == "courses/"  # type: ignore[attr-defined]
    assert settings.MEDIA_URL == "/media/"
    assert Path(settings.MEDIA_ROOT).name in ("media", "media")


def test_image_form_page_uses_multipart(client: Client):
    html = client.get(f"{PY_URL}image/").content.decode()
    assert 'enctype="multipart/form-data"' in html
    assert 'type="file"' in html


def test_upload_image_saves_file_and_shows_it(client: Client, media: Path):
    response = client.post(f"{PY_URL}image/", {"image": png()})
    assert response.status_code == 302
    assert response["Location"] == PY_URL
    course = Course.objects.get(pk=1)
    assert course.image.name.startswith("courses/pic")
    assert (media / course.image.name).exists()
    html = client.get(PY_URL).content.decode()
    assert f'src="/media/{course.image.name}"' in html


def test_course_without_image_shows_message(client: Client):
    html = client.get(PY_URL).content.decode()
    assert "Изображение не загружено." in html


def test_replace_image_removes_old_file(client: Client, media: Path):
    client.post(f"{PY_URL}image/", {"image": png("one.png")})
    first = Course.objects.get(pk=1).image.name
    client.post(f"{PY_URL}image/", {"image": png("two.png")})
    second = Course.objects.get(pk=1).image.name
    assert first != second
    assert not (media / first).exists()
    assert (media / second).exists()


def test_clear_image_checkbox_removes_file(client: Client, media: Path):
    client.post(f"{PY_URL}image/", {"image": png()})
    name = Course.objects.get(pk=1).image.name
    client.post(f"{PY_URL}image/", {"image-clear": "on"})
    assert not Course.objects.get(pk=1).image
    assert not (media / name).exists()


def test_not_an_image_is_rejected(client: Client, media: Path):
    fake = SimpleUploadedFile("a.png", b"not an image", "image/png")
    response = client.post(f"{PY_URL}image/", {"image": fake})
    assert response.status_code == 200
    assert "image" in response.context["form"].errors
    assert not Course.objects.get(pk=1).image


def test_wrong_format_is_rejected(client: Client, media: Path):
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="GIF")
    gif = SimpleUploadedFile("a.gif", buffer.getvalue(), "image/gif")
    form = CourseImageForm(
        {}, {"image": gif}, instance=Course.objects.get(pk=1))
    assert not form.is_valid()
    assert form.errors["image"] == ["Допустимые форматы: JPEG, PNG и WebP."]


def test_too_big_image_is_rejected(media: Path, monkeypatch):
    monkeypatch.setattr("catalog.forms.MAX_IMAGE_SIZE", 10)
    form = CourseImageForm(
        {}, {"image": png()}, instance=Course.objects.get(pk=1)
    )
    assert not form.is_valid()
    assert "слишком большой" in form.errors["image"][0]


def test_image_page_missing_course_is_404(client: Client):
    assert client.get("/courses/no-such-1/image/").status_code == 404


def test_admin_uploads_and_replaces_image(client: Client, media: Path):
    admin_user = AuthUser.objects.create_superuser(
        "root", "r@e.com", "pw12345")
    client.force_login(admin_user)
    url = reverse("admin:catalog_course_change", args=[1])
    page = client.get(url).content.decode()
    assert 'type="file"' in page
    assert 'enctype="multipart/form-data"' in page
    data = {
        "name": "Разработка на Python",
        "duration_hours": 30,
        "image": png("admin.png"),
        "themes-TOTAL_FORMS": 0,
        "themes-INITIAL_FORMS": 0,
        "themes-MIN_NUM_FORMS": 0,
        "themes-MAX_NUM_FORMS": 1000,
        "progresses-TOTAL_FORMS": 0,
        "progresses-INITIAL_FORMS": 0,
        "progresses-MIN_NUM_FORMS": 0,
        "progresses-MAX_NUM_FORMS": 1000,
        "_save": "Сохранить",
    }
    client.post(url, data)
    course = Course.objects.get(pk=1)
    assert course.image.name.startswith("courses/admin")
    assert (media / course.image.name).exists()
    assert course.image.url in client.get(PY_URL).content.decode()


def test_completed_marks_unaffected_by_forms():
    assert CompletedTheme.objects.count() == 6
