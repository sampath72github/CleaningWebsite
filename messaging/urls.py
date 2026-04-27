from django.urls import path
from . import views

app_name = "messaging"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("new/", views.new_thread, name="new_thread"),
    path("<int:pk>/", views.thread_detail, name="thread_detail"),
]
