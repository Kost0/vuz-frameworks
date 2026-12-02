"""Обязательная дата начала и уникальность только активных записей."""

import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("progress", "0005_populate_start_date"),
    ]

    operations = [
        migrations.AlterField(
            model_name="progress",
            name="start_date",
            field=models.DateField(
                default=django.utils.timezone.localdate,
                help_text=(
                    "Дата, с которой студент начинает проходить курс."
                ),
                verbose_name="Дата начала",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="progress",
            name="unique_progress_for_user_and_course",
        ),
        migrations.AddConstraint(
            model_name="progress",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "active")),
                fields=("user", "course"),
                name="unique_active_progress_for_user_and_course",
            ),
        ),
    ]
