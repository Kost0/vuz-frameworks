"""Дата начала обучения: поле добавляется как необязательное."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("progress", "0003_migrate_progress_statuses"),
    ]

    operations = [
        migrations.AddField(
            model_name="progress",
            name="start_date",
            field=models.DateField(
                null=True,
                verbose_name="Дата начала",
            ),
        ),
    ]
