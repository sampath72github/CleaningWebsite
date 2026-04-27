from django.urls import path
from . import views

app_name = "billing"

urlpatterns = [
    path("", views.invoice_list, name="invoice_list"),
    path("<int:pk>/", views.invoice_detail, name="invoice_detail"),
    path("<int:pk>/checkout/", views.checkout_start, name="checkout_start"),
    path("<int:pk>/payment-success/", views.payment_success, name="payment_success"),
    path("webhook/stripe/", views.stripe_webhook, name="stripe_webhook"),
]
