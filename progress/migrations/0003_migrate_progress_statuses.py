"""Перенос существующих данных в поле status (миграция данных).

Булева признака отмены в проекте не было, поэтому статус выводится из
отметок: прогресс, в котором пройдены все темы курса, получает статус
«Завершено», остальные остаются «В процессе». Прекращённых записей в
старых данных нет, их создают позже методом drop() или в админ-панели.
"""

from django.db import migrations
from django.db.models import Count


def migrate_progress_statuses(apps, schema_editor):
    Progress = apps.get_model("progress", "Progress")
    rows = Progress.objects.annotate(
        themes_total=Count("course__themes", distinct=True),
        done=Count("completed_marks", distinct=True),
    )
    finished = [
        row.pk for row in rows
        if row.themes_total and row.done >= row.themes_total
    ]
    Progress.objects.filter(pk__in=finished).update(status="completed")
    Progress.objects.exclude(pk__in=finished).update(status="active")


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
        ("progress", "0002_progress_status"),
    ]

    operations = [
        migrations.RunPython(
            migrate_progress_statuses, migrations.RunPython.noop
        ),
    ]
