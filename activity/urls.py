from django.urls import path

from . import views


urlpatterns = [
    path("", views.activity, name="activity"),
    path("success/", views.success, name="success"),
    path("activity_lists/", views.activity_lists, name="activity_lists"),
    path(
        "manage/",
        views.manage_blocks_and_activities,
        name="manage_blocks_and_activities",
    ),
    path("manage/bookings/", views.manage_bookings, name="manage_bookings"),
]
