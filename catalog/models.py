"""Модели курса и темы курса (сущности Course и Theme из ПР3)."""

from typing import TYPE_CHECKING, Any, ClassVar

from django.db import models
from django.db.models import Case, Count, Q, Value, When
from django.urls import reverse
from django.utils.text import slugify
from unidecode import unidecode

from homepage.models import TimeStampedModel


if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import (
        RelatedManager,
    )

    from progress.models import CompletedTheme, Progress


def make_base_slug(name: str) -> str:
    """Транслитерировать название и привести его к виду для URL."""
    return slugify(unidecode(name)) or "course"


def annotate_counts(
    courses: models.QuerySet["Course"],
) -> models.QuerySet["Course"]:
    """Добавить курсам число тем и число студентов.

    Группировка идёт по двум связям сразу (темы и прогресс), поэтому
    строки курса после соединения повторяются: distinct=True не даёт
    посчитать одну тему или одного студента несколько раз. Курс без
    тем или без студентов остаётся в результате со значением 0.
    """
    return courses.annotate(
        themes_count=Count("themes", distinct=True),
        students_count=Count("progresses", distinct=True),
    )


class CourseManager(models.Manager["Course"]):
    """Готовые выборки курсов: их используют сразу несколько страниц."""

    def with_counts(self) -> models.QuerySet["Course"]:
        """Все курсы с числом тем и числом студентов."""
        return annotate_counts(self.all())

    def search(self, text: str) -> models.QuerySet["Course"]:
        """Поиск по названию курса или по названию любой его темы.

        Темы ищутся подзапросом, а не соединением: так число тем и
        студентов в карточке курса не зависит от найденных тем. Счётчики
        добавляются после поиска функцией annotate_counts().
        """
        matching_themes = Theme.objects.filter(name__icontains=text)
        return self.filter(
            Q(name__icontains=text)
            | Q(pk__in=matching_themes.values("course_id"))
        )

    def not_started_by(self, user: models.Model) -> models.QuerySet["Course"]:
        """Курсы, по которым у студента ещё нет записи о прогрессе.

        exclude() по обратной связи строит подзапрос NOT IN, поэтому курсы,
        у которых нет ни одного прогресса, тоже попадают в результат.
        """
        return self.with_counts().exclude(progresses__user=user)

    def available_for(
        self, user: models.Model
    ) -> models.QuerySet["Course"]:
        """Курсы, которые студент может начать или продолжить.

        Курс занят, если у студента по нему есть активный или
        завершённый прогресс. Прекращённый прогресс курс не блокирует:
        студент может вернуться к нему. Идентификаторы занятых курсов
        берутся подзапросом и исключаются из результата.
        """
        from progress.models import Progress

        busy_course_ids = (
            Progress.objects.filter(user=user)
            .exclude(status=Progress.Status.DROPPED)
            .values("course_id")
        )
        return self.with_counts().exclude(pk__in=busy_course_ids)


class Course(TimeStampedModel):
    """Учебный курс."""

    # Порог «длинного курса» в часах (используется в GeneratedField).
    LONG_COURSE_HOURS = 40

    name = models.CharField(
        max_length=200,
        verbose_name="Название курса",
    )

    # Адрес страницы курса: латиница, цифры и дефисы. Формируется в
    # save() из названия и первичного ключа, поэтому уникален.
    slug = models.SlugField(
        max_length=180,
        unique=True,
        editable=False,
        verbose_name="URL-идентификатор",
    )

    duration_hours = models.PositiveIntegerField(
        default=20,
        verbose_name="Длительность, ч",
        help_text="Примерное число часов, необходимое для прохождения.",
    )

    # Изображение курса: файл лежит в MEDIA_ROOT/courses/, в базе
    # хранится только путь к нему.
    image = models.ImageField(
        upload_to="courses/",
        blank=True,
        null=True,
        verbose_name="Изображение",
        help_text="Файл JPEG, PNG или WebP, не более 2 МБ.",
    )

    # Значение вычисляет и хранит сама база данных (db_persist=True):
    # при изменении duration_hours оно пересчитывается автоматически.
    is_long = models.GeneratedField(
        expression=Case(
            When(duration_hours__gte=LONG_COURSE_HOURS, then=Value(True)),
            default=Value(False),
            output_field=models.BooleanField(),
        ),
        output_field=models.BooleanField(),
        db_persist=True,
        verbose_name="Длинный курс",
    )

    objects: ClassVar[CourseManager] = (  # pyright: ignore
        CourseManager()
    )

    if TYPE_CHECKING:
        # Обратные связи: Theme.course и Progress.course.
        themes: RelatedManager["Theme"]
        progresses: RelatedManager["Progress"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        """Адрес страницы курса; reverse() подставляет slug в маршрут."""
        return reverse("catalog:course_detail", kwargs={"slug": self.slug})

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Сохранить курс, при необходимости сформировав slug.

        Slug строится один раз: транслитерация названия и первичный ключ.
        У нового курса ключа ещё нет, поэтому он сначала сохраняется,
        а slug дописывается вторым запросом.
        """
        if self.slug:
            super().save(*args, **kwargs)
            return
        base_slug = make_base_slug(self.name)
        if self.pk:
            self.slug = f"{base_slug}-{self.pk}"
            super().save(*args, **kwargs)
            return
        # Временный slug: поле уникально и не допускает повторяющихся
        # пустых значений у нескольких новых объектов.
        self.slug = f"{base_slug}-new"
        super().save(*args, **kwargs)
        self.slug = f"{base_slug}-{self.pk}"
        super().save(update_fields=["slug"])

    class Meta(TimeStampedModel.Meta):
        ordering = ["name"]
        verbose_name = "Курс"
        verbose_name_plural = "Курсы"


class Theme(TimeStampedModel):
    """Тема курса.

    В адресах страниц используется номер темы внутри курса (`number`),
    поэтому у темы два идентификатора: `pk` – ключ в таблице и `number` –
    порядковый номер в курсе.
    """

    # Темы принадлежат курсу и без него не существуют, поэтому при
    # удалении курса удаляются и его темы (CASCADE). Если тема уже
    # отмечена студентом пройденной, удаление запретит PROTECT в модели
    # CompletedTheme.
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="themes",
        verbose_name="Курс",
    )
    course_id: int

    number = models.PositiveIntegerField(
        verbose_name="Номер темы в курсе",
    )

    name = models.CharField(
        max_length=200,
        verbose_name="Название темы",
    )

    # Текст темы необязателен: пустая строка – «текст ещё не добавлен».
    content = models.TextField(
        blank=True,
        default="",
        verbose_name="Текст темы",
    )

    if TYPE_CHECKING:
        # Обратные связи: CompletedTheme.theme и Progress.completed_themes.
        completed_marks: RelatedManager["CompletedTheme"]
        completed_in: RelatedManager["Progress"]

    def __str__(self) -> str:
        return f"{self.number}. {self.name}"

    class Meta(TimeStampedModel.Meta):
        ordering = ["course_id", "number"]
        verbose_name = "Тема"
        verbose_name_plural = "Темы"
        constraints = [
            # Номер темы уникален только внутри курса.
            models.UniqueConstraint(
                fields=["course", "number"],
                name="unique_theme_number_in_course",
            ),
        ]
