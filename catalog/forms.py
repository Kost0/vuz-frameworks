"""Формы каталога: загрузка изображения курса."""

from typing import Any

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from catalog.models import Course
from homepage.forms import BootstrapModelForm

MAX_IMAGE_SIZE = 2 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


class CourseImageForm(BootstrapModelForm):
    """Загрузка и замена изображения курса.

    Форма принимает файл из request.FILES. Pillow проверяет, что файл –
    действительно изображение; дополнительно ограничены размер и формат.
    """

    class Meta:
        model = Course
        fields = ["image"]
        labels = {"image": "Изображение курса"}
        widgets = {
            "image": forms.ClearableFileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp"}
            ),
        }

    def clean_image(self) -> Any:
        image = self.cleaned_data.get("image")
        # False – отмечен флажок «Очистить», None – файл не выбирали.
        if not isinstance(image, UploadedFile):
            return image
        if image.size is not None and image.size > MAX_IMAGE_SIZE:
            raise ValidationError(
                "Файл слишком большой: допустимо не более 2 МБ.",
                code="too_big",
            )
        pillow_image = getattr(image, "image", None)
        image_format = getattr(pillow_image, "format", None)
        if image_format not in ALLOWED_IMAGE_FORMATS:
            raise ValidationError(
                "Допустимые форматы: JPEG, PNG и WebP.", code="bad_format"
            )
        return image

    def save(self, commit: bool = True) -> Course:
        # К этому моменту instance уже содержит новый файл, поэтому имя
        # прежнего изображения читается из базы.
        old_name = ""
        if self.instance.pk:
            old_name = (
                Course.objects.filter(pk=self.instance.pk)
                .values_list("image", flat=True)
                .first()
            ) or ""
        course = super().save(commit=commit)
        # Старый файл удаляется, если изображение заменили или очистили.
        if commit and old_name and course.image.name != old_name:
            course.image.storage.delete(old_name)
        return course
