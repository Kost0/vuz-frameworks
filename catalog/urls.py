from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.course_list, name="course_list"),
    path("available/", views.available_courses, name="available"),
    path("<int:course_id>/", views.course_detail, name="course_detail"),
    path(
        "<int:course_id>/themes/<int:theme_id>/",
        views.theme_detail,
        name="theme_detail",
    ),
    path(
        "<int:course_id>/themes/<int:theme_id>/complete/",
        views.theme_complete,
        name="theme_complete",
    ),
]
