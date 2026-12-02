"""Маршрутизация верхнего уровня: приложения подключаются через include()."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("homepage.urls")),
    path("", include("accounts.urls")),
    path("courses/", include("catalog.urls")),
    path("progress/", include("progress.urls")),
]

if getattr(settings, "USE_DEBUG_TOOLBAR", False):
    urlpatterns.insert(
        0, path("__debug__/", include("debug_toolbar.urls"))
    )

if settings.DEBUG:
    # В режиме разработки Django сам раздаёт загруженные файлы.
    urlpatterns += static(
        settings.MEDIA_URL, document_root=settings.MEDIA_ROOT
    )

handler404 = "homepage.views.page_not_found"
