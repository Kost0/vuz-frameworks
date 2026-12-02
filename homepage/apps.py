from django.apps import AppConfig


class HomepageConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "homepage"

    def ready(self) -> None:
        # Поиск без учёта регистра для кириллицы (см. sqlite_like.py).
        from homepage.sqlite_like import connect_signal

        connect_signal()
