"""Общая абстрактная модель проекта (ПР9)."""

from django.db import models


class TimeStampedModel(models.Model):
    """Абстрактная модель с датами создания и изменения записи.

    Таблица для неё не создаётся: поля копируются в таблицы моделей-
    наследников (User, Course, Theme, Progress). Так одни и те же поля
    не приходится описывать в каждой модели заново.
    """

    # auto_now_add: значение задаётся один раз, при создании записи.
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Создано",
    )

    # auto_now: значение обновляется при каждом сохранении объекта.
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Изменено",
    )

    class Meta:
        abstract = True
