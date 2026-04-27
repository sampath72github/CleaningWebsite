from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.welcome, name="welcome"),
    path("contact/", views.contact_submit, name="contact_submit"),
]
