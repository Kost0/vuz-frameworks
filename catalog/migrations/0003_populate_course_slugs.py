"""Заполнение slug у существующих курсов (миграция данных)."""

from django.db import migrations
from django.utils.text import slugify
from unidecode import unidecode


def populate_course_slugs(apps, schema_editor):
    # Историческая модель соответствует состоянию базы на этот момент.
    Course = apps.get_model("catalog", "Course")
    for course in Course.objects.order_by("pk"):
        base_slug = slugify(unidecode(course.name)) or "course"
        # Первичный ключ в конце делает slug уникальным.
        course.slug = f"{base_slug}-{course.pk}"
        course.save(update_fields=["slug"])


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_course_slug_duration_is_long"),
    ]

    operations = [
        migrations.RunPython(populate_course_slugs, migrations.RunPython.noop),
    ]
