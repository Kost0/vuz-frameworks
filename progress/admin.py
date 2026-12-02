"""Панель администрирования: прогресс и пройденные темы."""

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from progress.models import CompletedTheme, Progress


class CompletedThemeInline(admin.TabularInline):
    model = CompletedTheme
    fields = ("theme", "completed_at")
    extra = 0
    autocomplete_fields = ("theme",)


@admin.register(Progress)
class ProgressAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "course",
        "status",
        "start_date",
        "percent_done",
        "created_at",
    )
    list_display_links = ("id",)
    list_filter = ("status", "course", "created_at")
    search_fields = ("user__name", "course__name")
    ordering = ("-created_at", "-id")
    list_per_page = 20
    date_hierarchy = "created_at"
    list_select_related = ("user", "course")
    autocomplete_fields = ("user", "course")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (CompletedThemeInline,)
    actions = ("drop_progress", "resume_progress")

    def get_queryset(self, request: HttpRequest) -> QuerySet[Progress]:
        # Процент считает база: with_stats() добавляет поле percent.
        return super().get_queryset(request).with_stats()  # type: ignore

    @admin.display(description="Пройдено, %", ordering="percent")
    def percent_done(self, obj: Progress) -> str:
        return f"{getattr(obj, 'percent', 0):.0f}"

    @admin.action(description="Прекратить выбранный прогресс")
    def drop_progress(
        self, request: HttpRequest, queryset: QuerySet[Progress]
    ) -> None:
        count = 0
        for progress in queryset:
            progress.drop()
            count += 1
        self.message_user(
            request, f"Прекращено записей: {count}.", messages.SUCCESS
        )

    @admin.action(description="Возобновить выбранный прогресс")
    def resume_progress(
        self, request: HttpRequest, queryset: QuerySet[Progress]
    ) -> None:
        count = 0
        for progress in queryset:
            # Статус снова считается по отметкам: ACTIVE или COMPLETED.
            progress.resume()
            count += 1
        self.message_user(
            request, f"Возобновлено записей: {count}.", messages.SUCCESS
        )
