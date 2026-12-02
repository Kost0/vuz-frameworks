from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.course_list, name="course_list"),
    path("available/", views.available_courses, name="available"),
    # Старые адреса с числовым идентификатором (должны стоять выше
    # маршрутов со slug: конвертер slug тоже принимает цифры).
    path(
        "<int:course_id>/",
        views.course_redirect,
        name="course_by_id",
    ),
    path(
        "<int:course_id>/themes/<int:theme_id>/",
        views.theme_redirect,
        name="theme_by_id",
    ),
    path("<slug:slug>/", views.course_detail, name="course_detail"),
    path("<slug:slug>/image/", views.course_image, name="course_image"),
    path(
        "<slug:slug>/themes/<int:theme_id>/",
        views.theme_detail,
        name="theme_detail",
    ),
    path(
        "<slug:slug>/themes/<int:theme_id>/complete/",
        views.theme_complete,
        name="theme_complete",
    ),
]
