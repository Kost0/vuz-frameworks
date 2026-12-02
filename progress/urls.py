from django.urls import path

from . import views

app_name = "progress"

urlpatterns = [
    path("", views.progress_list, name="progress_list"),
    path("statistics/", views.statistics, name="statistics"),
    path("create/", views.progress_create, name="progress_create"),
    path(
        "<int:progress_id>/",
        views.progress_detail,
        name="progress_detail",
    ),
    path(
        "<int:progress_id>/edit/",
        views.progress_edit,
        name="progress_edit",
    ),
    path(
        "<int:progress_id>/drop/",
        views.progress_drop,
        name="progress_drop",
    ),
]
