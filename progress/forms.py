"""Формы прогресса: фильтр списка, создание и редактирование записи."""

from datetime import date, timedelta
from typing import Any

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import User
from catalog.models import Course
from homepage.forms import BootstrapForm, BootstrapModelForm
from progress.models import Progress

# Допустимые значения сортировки и размера страницы. Ключи сортировки
# сопоставляются с полями модели в progress.views.SORT_FIELDS.
SORT_CHOICES = [
    ("id", "По номеру"),
    ("student", "По студенту"),
    ("course", "По курсу"),
    ("percent", "По проценту (убывание)"),
    ("percent_asc", "По проценту (возрастание)"),
]
PER_PAGE_CHOICES = (2, 5, 10)

# Дата начала не может быть дальше этого числа дней от сегодняшней.
MAX_DAYS_AHEAD = 365


def validate_not_too_far(value: date) -> None:
    """Валидатор-функция: дата начала не позже чем через год."""
    limit = timezone.localdate() + timedelta(days=MAX_DAYS_AHEAD)
    if value > limit:
        raise ValidationError(
            "Дата начала не может быть позже чем через год.",
            code="too_far",
        )


class ProgressFilterForm(BootstrapForm):
    """Форма фильтрации списка прогресса (параметры приходят по GET).

    Все поля необязательны. Django сам проверяет типы: дату, число,
    существование студента и курса, допустимость значений выбора.
    """

    q = forms.CharField(
        required=False,
        max_length=100,
        label="Поиск",
        widget=forms.TextInput(attrs={"placeholder": "Студент или курс"}),
    )
    student = forms.ModelChoiceField(
        queryset=User.objects.order_by("name"),
        required=False,
        label="Студент",
        empty_label="Все студенты",
    )
    course = forms.ModelChoiceField(
        queryset=Course.objects.order_by("name"),
        required=False,
        label="Курс",
        empty_label="Все курсы",
    )
    status = forms.ChoiceField(
        required=False,
        label="Состояние",
        choices=[("all", "Любое"), *Progress.Status.choices],
    )
    start_date = forms.DateField(
        required=False,
        label="Дата начала",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    sort = forms.ChoiceField(
        required=False,
        label="Сортировать по",
        choices=SORT_CHOICES,
    )
    per_page = forms.TypedChoiceField(
        required=False,
        label="На странице",
        choices=[(size, str(size)) for size in PER_PAGE_CHOICES],
        coerce=int,
        empty_value=None,
    )


class ProgressForm(BootstrapModelForm):
    """Форма создания и редактирования записи о прогрессе.

    Статус в форму не входит: его меняют методы модели (прекращение,
    завершение по отметкам), а не пользовательский ввод.
    """

    class Meta:
        model = Progress
        fields = ["user", "course", "start_date"]
        labels = {
            "user": "Студент",
            "course": "Курс",
            "start_date": "Дата начала",
        }
        help_texts = {
            "user": "Выберите студента, который будет проходить курс.",
            "course": "Выберите курс из каталога.",
            "start_date": "Укажите дату начала обучения: не раньше "
            "сегодняшнего дня и не позже чем через год.",
        }
        widgets = {
            "start_date": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date"},
            ),
        }
        error_messages = {
            "start_date": {
                "invalid": "Введите дату в формате ГГГГ-ММ-ДД.",
            },
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        start_field = self.fields["start_date"]
        start_field.validators.append(validate_not_too_far)
        # У поля модели вызываемое значение по умолчанию, из-за чего
        # Django добавляет скрытое поле initial-start_date. Оно не нужно:
        # изменение даты определяется по значению из instance.
        start_field.show_hidden_initial = False

    def clean_start_date(self) -> date:
        """Запрет прошедшей даты (метод проверки одного поля).

        При редактировании правило применяется, только если дату
        изменили: старые записи с прошедшей датой остаются сохраняемыми.
        """
        start_date: date = self.cleaned_data["start_date"]
        is_new = self.instance.pk is None
        if (is_new or "start_date" in self.changed_data) and (
            start_date < timezone.localdate()
        ):
            raise ValidationError(
                "Нельзя указать дату начала в прошлом.", code="past_date"
            )
        return start_date

    def clean(self) -> dict[str, Any]:
        """Проверка связки «студент + курс» (несколько полей сразу).

        У студента не может быть двух активных записей по одному курсу.
        Прекращённые и завершённые записи курс не блокируют. При
        редактировании сама редактируемая запись исключается из проверки.
        """
        cleaned_data = super().clean() or {}
        user = cleaned_data.get("user")
        course = cleaned_data.get("course")
        if user and course and self.instance.status == (
            Progress.Status.ACTIVE
        ):
            busy = Progress.objects.active().filter(user=user, course=course)
            if self.instance.pk:
                busy = busy.exclude(pk=self.instance.pk)
            if busy.exists():
                raise ValidationError(
                    "Этот студент уже проходит выбранный курс.",
                    code="busy",
                )
        return cleaned_data
