"""Изображение курса (ImageField)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0004_course_slug_unique"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="image",
            field=models.ImageField(
                blank=True,
                help_text="Файл JPEG, PNG или WebP, не более 2 МБ.",
                null=True,
                upload_to="courses/",
                verbose_name="Изображение",
            ),
        ),
    ]
