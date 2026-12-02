"""Модели прогресса студента по курсу (сущность Progress из ПР3)."""

from datetime import date
from typing import TYPE_CHECKING, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, ExpressionWrapper, F, FloatField
from django.db.models.functions import Coalesce, NullIf, Round
from django.utils import timezone

from accounts.models import User
from catalog.models import Course, Theme
from homepage.models import TimeStampedModel


if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import (
        RelatedManager,
    )


class ProgressQuerySet(models.QuerySet["Progress"]):
    """Повторно используемые условия отбора прогресса.

    Методы возвращают QuerySet, поэтому их можно соединять в цепочку:
    Progress.objects.active().filter(...).with_stats().
    """

    def active(self) -> "ProgressQuerySet":
        """Прогресс в процессе обучения."""
        return self.filter(status=self.model.Status.ACTIVE)

    def dropped(self) -> "ProgressQuerySet":
        """Прекращённый прогресс (запись остаётся в базе)."""
        return self.filter(status=self.model.Status.DROPPED)

    def completed(self) -> "ProgressQuerySet":
        """Завершённый прогресс: пройдены все темы курса."""
        return self.filter(status=self.model.Status.COMPLETED)

    def started_on(self, day: date) -> "ProgressQuerySet":
        """Прогресс с указанной датой начала обучения."""
        return self.filter(start_date=day)

    def with_stats(self) -> "ProgressQuerySet":
        """Прогресс с числом тем курса, числом пройденных тем и процентом.

        annotate() добавляет вычисляемые поля к каждой записи. Число тем
        и число отметок считаются через два соединения сразу, поэтому
        используется distinct=True. NullIf защищает от деления на ноль
        для курса без тем, а Coalesce заменяет получившийся NULL нулём.
        """
        percent = Coalesce(
            Round(
                ExpressionWrapper(
                    100.0
                    * F("completed_count")
                    / NullIf(F("themes_count"), 0),
                    output_field=FloatField(),
                )
            ),
            0.0,
        )
        return self.annotate(
            themes_count=Count("course__themes", distinct=True),
            completed_count=Count("completed_marks", distinct=True),
        ).annotate(percent=percent)


class ProgressManager(models.Manager["Progress"]):
    """Менеджер прогресса: передаёт методы QuerySet в Progress.objects."""

    def get_queryset(self) -> ProgressQuerySet:
        return ProgressQuerySet(self.model, using=self._db)

    def active(self) -> ProgressQuerySet:
        return self.get_queryset().active()

    def dropped(self) -> ProgressQuerySet:
        return self.get_queryset().dropped()

    def completed(self) -> ProgressQuerySet:
        return self.get_queryset().completed()

    def started_on(self, day: date) -> ProgressQuerySet:
        return self.get_queryset().started_on(day)

    def with_stats(self) -> ProgressQuerySet:
        return self.get_queryset().with_stats()

    def current_for(
        self, user: User, course: Course
    ) -> "Progress | None":
        """Последняя запись студента по курсу (любого статуса) или None."""
        return (
            self.filter(user=user, course=course).order_by("-id").first()
        )


class Progress(TimeStampedModel):
    """Прогресс одного студента по одному курсу."""

    class Status(models.TextChoices):
        """Состояние прохождения курса (в базе хранится код)."""

        ACTIVE = "active", "В процессе"
        COMPLETED = "completed", "Завершено"
        DROPPED = "dropped", "Прекращено"

    # Удаление студента или курса не должно стирать историю прохождения,
    # поэтому PROTECT: пока есть прогресс, удалить их нельзя.
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="progresses",
        verbose_name="Студент",
    )
    user_id: int

    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="progresses",
        verbose_name="Курс",
    )
    course_id: int

    # Связь «многие ко многим» с собственной таблицей CompletedTheme:
    # у связи есть свои данные (дата отметки), поэтому указан through.
    completed_themes = models.ManyToManyField(
        Theme,
        through="CompletedTheme",
        related_name="completed_in",
        verbose_name="Пройденные темы",
    )

    start_date = models.DateField(
        default=timezone.localdate,
        verbose_name="Дата начала",
        help_text="Дата, с которой студент начинает проходить курс.",
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="Статус",
    )

    objects: ClassVar[ProgressManager] = (  # pyright: ignore
        ProgressManager()
    )

    if TYPE_CHECKING:
        # Обратная связь: CompletedTheme.progress.
        completed_marks: RelatedManager["CompletedTheme"]

        def get_status_display(self) -> str: ...

    def __str__(self) -> str:
        return f"{self.user} – {self.course}"

    def mark_completed(
        self, theme: Theme, day: date | None = None
    ) -> tuple["CompletedTheme", bool]:
        """Отметить тему пройденной (повторная отметка ничего не меняет).

        Возвращает отметку и признак того, что она только что создана.
        """
        if theme.course_id != self.course_id:
            raise ValueError("Тема относится к другому курсу.")
        mark = CompletedTheme.objects.get_or_create(
            progress=self,
            theme=theme,
            defaults={"completed_at": day},
        )
        self.sync_status()
        return mark

    def unmark_completed(self, theme: Theme) -> bool:
        """Снять отметку о прохождении темы. True, если отметка была."""
        deleted, _ = CompletedTheme.objects.filter(
            progress=self, theme=theme
        ).delete()
        self.sync_status()
        return deleted > 0

    def sync_status(self) -> None:
        """Привести статус в соответствие с отметками о прохождении.

        Все темы курса пройдены – COMPLETED, иначе ACTIVE. Так же
        возобновляется прекращённый прогресс, когда студент снова
        отмечает тему.
        """
        themes_total = Theme.objects.filter(course_id=self.course_id).count()
        done = self.completed_marks.count()
        new_status = (
            self.Status.COMPLETED
            if themes_total and done >= themes_total
            else self.Status.ACTIVE
        )
        if self.status != new_status:
            self.status = new_status
            self.save(update_fields=["status", "updated_at"])

    def resume(self) -> None:
        """Возобновить прогресс: статус снова считается по отметкам."""
        self.status = self.Status.ACTIVE
        self.save(update_fields=["status", "updated_at"])
        self.sync_status()

    def drop(self) -> None:
        """Прекратить (отменить) прохождение.

        Запись и отметки остаются в базе, меняется только статус:
        прекращённая запись больше не блокирует курс для студента.
        """
        self.status = self.Status.DROPPED
        self.save(update_fields=["status", "updated_at"])

    class Meta(TimeStampedModel.Meta):
        ordering = ["id"]
        verbose_name = "Прогресс"
        verbose_name_plural = "Прогресс студентов"
        constraints = [
            # У студента не может быть двух активных записей по одному
            # курсу. Прекращённые и завершённые записи курс не блокируют:
            # его можно начать заново.
            models.UniqueConstraint(
                fields=["user", "course"],
                condition=models.Q(status="active"),
                name="unique_active_progress_for_user_and_course",
            ),
        ]


class CompletedTheme(models.Model):
    """Отметка о том, что тема пройдена в рамках прогресса (связь M2M)."""

    # Отметки – часть прогресса, поэтому удаляются вместе с ним.
    progress = models.ForeignKey(
        Progress,
        on_delete=models.CASCADE,
        related_name="completed_marks",
        verbose_name="Прогресс",
    )
    progress_id: int

    # Тему с отметками удалить нельзя: так не теряется история.
    theme = models.ForeignKey(
        Theme,
        on_delete=models.PROTECT,
        related_name="completed_marks",
        verbose_name="Тема",
    )
    theme_id: int

    # Для данных, перенесённых из JSON, дата неизвестна: поле допускает
    # NULL (null=True) и пустое значение в формах (blank=True).
    completed_at = models.DateField(
        null=True,
        blank=True,
        verbose_name="Дата прохождения",
    )

    def __str__(self) -> str:
        return f"{self.progress}: {self.theme}"

    def clean(self) -> None:
        """Тема должна относиться к курсу, по которому идёт прогресс."""
        if not self.theme_id or not self.progress_id:
            return
        if self.theme.course_id != self.progress.course_id:
            raise ValidationError("Тема относится к другому курсу.")

    class Meta:
        ordering = ["progress_id", "id"]
        verbose_name = "Пройденная тема"
        verbose_name_plural = "Пройденные темы"
        constraints = [
            # Одну тему нельзя отметить в одном прогрессе дважды.
            models.UniqueConstraint(
                fields=["progress", "theme"],
                name="unique_completed_theme_in_progress",
            ),
        ]
