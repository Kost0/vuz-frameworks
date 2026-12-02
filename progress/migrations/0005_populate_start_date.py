"""Заполнение даты начала у существующих записей (миграция данных).

Дата начала берётся из даты создания записи в часовом поясе проекта.
"""

from django.db import migrations
from django.utils import timezone


def populate_start_date(apps, schema_editor):
    Progress = apps.get_model("progress", "Progress")
    for progress in Progress.objects.filter(start_date__isnull=True):
        progress.start_date = timezone.localtime(progress.created_at).date()
        progress.save(update_fields=["start_date"])


class Migration(migrations.Migration):

    dependencies = [
        ("progress", "0004_progress_start_date"),
    ]

    operations = [
        migrations.RunPython(populate_start_date, migrations.RunPython.noop),
    ]
