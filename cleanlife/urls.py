from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from billing.views import financial_dashboard
from scheduling.views import schedule_calendar

# Custom admin views appear before admin.site.urls so Django matches them first
urlpatterns = [
    path("admin/financial-dashboard/", staff_member_required(financial_dashboard), name="admin_financial_dashboard"),
    path("admin/schedule-calendar/", staff_member_required(schedule_calendar), name="admin_schedule_calendar"),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("portal/", include("accounts.urls", namespace="portal")),
    path("portal/schedule/", include("scheduling.urls", namespace="scheduling")),
    path("portal/billing/", include("billing.urls", namespace="billing")),
    path("portal/messages/", include("messaging.urls", namespace="messaging")),
    path("", include("core.urls", namespace="core")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
