from django.contrib import admin
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from scheduling.models import ServiceType, ServicePlan, Appointment, ScheduleChangeRequest, Feedback


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "base_price", "duration_hours", "is_active", "display_order"]
    list_editable = ["base_price", "is_active", "display_order"]
    search_fields = ["name"]
    ordering = ["display_order"]


class AppointmentInline(admin.TabularInline):
    model = Appointment
    extra = 0
    fields = ["scheduled_date", "scheduled_time", "status", "service_type"]
    readonly_fields = ["created_at"] if False else []
    show_change_link = True


@admin.register(ServicePlan)
class ServicePlanAdmin(admin.ModelAdmin):
    list_display = ["customer", "service_type", "frequency", "price", "is_active", "next_invoice_date", "start_date"]
    list_filter = ["frequency", "is_active", "service_type"]
    search_fields = ["customer__user__first_name", "customer__user__last_name", "customer__user__email"]
    raw_id_fields = ["customer"]
    inlines = [AppointmentInline]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["customer", "scheduled_date", "scheduled_time", "service_type", "status", "team_display"]
    list_filter = ["status", "scheduled_date", "service_type"]
    search_fields = ["customer__user__first_name", "customer__user__last_name", "customer__user__email"]
    filter_horizontal = ["assigned_team"]
    readonly_fields = ["created_at", "updated_at"]
    date_hierarchy = "scheduled_date"
    actions = ["mark_completed", "mark_cancelled", "send_reminder_email"]

    def team_display(self, obj) -> str:
        names = [str(m) for m in obj.assigned_team.all()]
        return ", ".join(names) if names else "—"
    team_display.short_description = "Team"

    @admin.action(description="Mark selected appointments as Completed")
    def mark_completed(self, request, queryset):
        queryset.update(status=Appointment.STATUS_COMPLETED)

    @admin.action(description="Mark selected appointments as Cancelled")
    def mark_cancelled(self, request, queryset):
        queryset.update(status=Appointment.STATUS_CANCELLED)

    @admin.action(description="Send schedule reminder email to customers")
    def send_reminder_email(self, request, queryset):
        sent = 0
        for appt in queryset.select_related("customer__user", "service_type"):
            try:
                send_mail(
                    subject="[CleanLife] Upcoming Cleaning Reminder",
                    message=(
                        f"Hi {appt.customer.full_name},\n\n"
                        f"This is a friendly reminder that your {appt.service_type.name} is "
                        f"scheduled for {appt.scheduled_date} at {appt.scheduled_time}.\n\n"
                        "If you need to make changes, please log in to your portal.\n\n"
                        "— The CleanLife LLC Team"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[appt.customer.email],
                    fail_silently=True,
                )
                sent += 1
            except Exception:
                pass
        self.message_user(request, f"Sent reminders to {sent} customer(s).")


@admin.register(ScheduleChangeRequest)
class ScheduleChangeRequestAdmin(admin.ModelAdmin):
    list_display = ["customer", "appointment", "requested_date", "requested_time", "status", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["customer__user__first_name", "customer__user__last_name"]
    readonly_fields = ["customer", "appointment", "requested_date", "requested_time", "reason", "created_at"]
    actions = ["approve_requests", "deny_requests"]

    @admin.action(description="Approve selected change requests")
    def approve_requests(self, request, queryset):
        for req in queryset:
            req.appointment.scheduled_date = req.requested_date
            req.appointment.scheduled_time = req.requested_time
            req.appointment.status = Appointment.STATUS_RESCHEDULED
            req.appointment.save(update_fields=["scheduled_date", "scheduled_time", "status"])
            req.status = ScheduleChangeRequest.STATUS_APPROVED
            req.save(update_fields=["status", "updated_at"])
            _notify_customer_change_request(req, approved=True)
        self.message_user(request, f"Approved {queryset.count()} request(s).")

    @admin.action(description="Deny selected change requests")
    def deny_requests(self, request, queryset):
        queryset.update(status=ScheduleChangeRequest.STATUS_DENIED)
        for req in queryset:
            _notify_customer_change_request(req, approved=False)
        self.message_user(request, f"Denied {queryset.count()} request(s).")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ["customer", "rating", "appointment", "created_at"]
    list_filter = ["rating", "created_at"]
    search_fields = ["customer__user__first_name", "customer__user__last_name", "comment"]
    readonly_fields = ["customer", "appointment", "rating", "comment", "created_at"]


def _notify_customer_change_request(req, approved: bool) -> None:
    action = "approved" if approved else "denied"
    send_mail(
        subject=f"[CleanLife] Your reschedule request has been {action}",
        message=(
            f"Hi {req.customer.full_name},\n\n"
            f"Your request to reschedule your appointment to {req.requested_date} "
            f"at {req.requested_time} has been {action}.\n\n"
            + (f"Your appointment has been updated.\n" if approved else
               "Please contact us if you have questions.\n")
            + "\n— The CleanLife LLC Team"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[req.customer.email],
        fail_silently=True,
    )
