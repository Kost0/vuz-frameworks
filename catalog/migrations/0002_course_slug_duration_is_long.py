"""Добавление slug, длительности и вычисляемого признака длинного курса.

Slug пока не уникален и может быть пустым: сначала его нужно заполнить
у существующих курсов (миграция 0003), и только потом добавлять
ограничение уникальности (миграция 0004).
"""

from django.db import migrations, models
from django.db.models import Case, Value, When


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="slug",
            field=models.SlugField(
                blank=True,
                default="",
                editable=False,
                max_length=180,
                verbose_name="URL-идентификатор",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="course",
            name="duration_hours",
            field=models.PositiveIntegerField(
                default=20,
                help_text=(
                    "Примерное число часов, необходимое для прохождения."
                ),
                verbose_name="Длительность, ч",
            ),
        ),
        migrations.AddField(
            model_name="course",
            name="is_long",
            field=models.GeneratedField(
                db_persist=True,
                expression=Case(
                    When(duration_hours__gte=40, then=Value(True)),
                    default=Value(False),
                    output_field=models.BooleanField(),
                ),
                output_field=models.BooleanField(),
                verbose_name="Длинный курс",
            ),
        ),
    ]
