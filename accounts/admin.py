"""Панель администрирования: студенты."""

from django.contrib import admin
from django.db.models import Count, QuerySet
from django.http import HttpRequest

from accounts.models import User
from progress.models import Progress


class ProgressInline(admin.TabularInline):
    """Прогресс студента по курсам внутри карточки студента."""

    model = Progress
    fields = ("course", "status", "created_at")
    readonly_fields = ("created_at",)
    extra = 0
    can_delete = False
    show_change_link = True
    autocomplete_fields = ("course",)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "courses_count", "created_at")
    list_display_links = ("name",)
    search_fields = ("name", "email")
    list_filter = ("created_at",)
    ordering = ("name",)
    list_per_page = 20
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (ProgressInline,)

    def get_queryset(self, request: HttpRequest) -> QuerySet[User]:
        # Число курсов считает база одним запросом для всех строк списка.
        return super().get_queryset(request).annotate(
            courses_total=Count("progresses")
        )

    @admin.display(description="Курсов", ordering="courses_total")
    def courses_count(self, obj: User) -> int:
        return getattr(obj, "courses_total", 0)
