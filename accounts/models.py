"""Модель студента (сущность User из ПР3)."""

from typing import TYPE_CHECKING

from django.db import models

from homepage.models import TimeStampedModel


if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import (
        RelatedManager,
    )

    from progress.models import Progress


class User(TimeStampedModel):
    """Студент трекера обучения.

    Это не модель аутентификации Django: вход в проекте выполняется по
    имени студента без пароля (ПР5), поэтому модель хранит только данные
    предметной области.
    """

    # Имя уникально: по нему студент входит в систему.
    name = models.CharField(
        max_length=200,
        unique=True,
        verbose_name="Имя студента",
    )

    # EmailField проверяет формат адреса, а unique=True – его уникальность.
    email = models.EmailField(
        unique=True,
        verbose_name="Электронная почта",
    )

    if TYPE_CHECKING:
        # Обратная связь из Progress.user (related_name="progresses").
        progresses: RelatedManager["Progress"]

    def __str__(self) -> str:
        return self.name

    class Meta(TimeStampedModel.Meta):
        ordering = ["name"]
        verbose_name = "Студент"
        verbose_name_plural = "Студенты"
