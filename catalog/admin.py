"""Панель администрирования: курсы и темы."""

from django.contrib import admin
from django.db.models import Count, QuerySet
from django.http import HttpRequest
from django.utils.html import format_html
from django.utils.safestring import SafeString

from catalog.models import Course, Theme
from progress.models import Progress


class ThemeInline(admin.TabularInline):
    model = Theme
    fields = ("number", "name")
    extra = 0


class CourseProgressInline(admin.TabularInline):
    """Студенты, проходящие курс (просмотр связанного прогресса)."""

    model = Progress
    fields = ("user", "status", "created_at")
    readonly_fields = ("created_at",)
    extra = 0
    can_delete = False
    show_change_link = True
    autocomplete_fields = ("user",)
    verbose_name = "Прогресс студента"
    verbose_name_plural = "Прогресс студентов по курсу"


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "duration_hours",
        "is_long",
        "themes_count",
        "students_count",
        "site_link",
    )
    list_display_links = ("name",)
    # Длительность можно менять прямо в списке; is_long пересчитает БД.
    list_editable = ("duration_hours",)
    search_fields = ("name", "themes__name")
    list_filter = ("is_long", "created_at")
    ordering = ("name",)
    list_per_page = 20
    readonly_fields = ("id", "slug", "is_long", "created_at", "updated_at")
    inlines = (ThemeInline, CourseProgressInline)
    # Ссылка «Смотреть на сайте» включена по умолчанию (view_on_site) и
    # строится из Course.get_absolute_url().

    def get_queryset(self, request: HttpRequest) -> QuerySet[Course]:
        return super().get_queryset(request).annotate(
            themes_total=Count("themes", distinct=True),
            students_total=Count("progresses", distinct=True),
        )

    @admin.display(description="Тем", ordering="themes_total")
    def themes_count(self, obj: Course) -> int:
        return getattr(obj, "themes_total", 0)

    @admin.display(description="Студентов", ordering="students_total")
    def students_count(self, obj: Course) -> int:
        return getattr(obj, "students_total", 0)

    @admin.display(description="Страница на сайте")
    def site_link(self, obj: Course) -> SafeString:
        return format_html(
            '<a href="{}" target="_blank">Открыть</a>',
            obj.get_absolute_url(),
        )


@admin.register(Theme)
class ThemeAdmin(admin.ModelAdmin):
    list_display = ("name", "course", "number")
    list_display_links = ("name",)
    list_filter = ("course",)
    search_fields = ("name", "content", "course__name")
    list_select_related = ("course",)
    autocomplete_fields = ("course",)
    ordering = ("course", "number")
    list_per_page = 20
