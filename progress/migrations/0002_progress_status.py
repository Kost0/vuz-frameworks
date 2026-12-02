"""Добавление статуса прогресса (TextChoices)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("progress", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="progress",
            name="status",
            field=models.CharField(
                choices=[
                    ("active", "В процессе"),
                    ("completed", "Завершено"),
                    ("dropped", "Прекращено"),
                ],
                default="active",
                max_length=12,
                verbose_name="Статус",
            ),
        ),
    ]
