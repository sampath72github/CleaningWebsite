from django.urls import path
from . import views

app_name = "scheduling"

urlpatterns = [
    path("", views.schedule_list, name="schedule_list"),
    path("<int:appointment_pk>/request-change/", views.change_request_create, name="change_request_create"),
    path("<int:appointment_pk>/feedback/", views.feedback_create, name="feedback_create"),
]
