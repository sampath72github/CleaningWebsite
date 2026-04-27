from decimal import Decimal
from django.contrib import admin
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from billing.models import Invoice, InvoiceLineItem, Payment, CreditNote, LateFeePolicy


class InvoiceLineItemInline(admin.TabularInline):
    model = InvoiceLineItem
    extra = 1
    fields = ["description", "item_type", "quantity", "unit_price", "total"]
    readonly_fields = ["total"]


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    fields = ["amount", "payment_method", "status", "created_at", "stripe_payment_intent_id"]
    readonly_fields = ["created_at", "stripe_payment_intent_id"]


@admin.register(LateFeePolicy)
class LateFeePolicyAdmin(admin.ModelAdmin):
    list_display = ["name", "fee_type", "grace_period_days", "flat_amount", "percentage_rate", "compound", "is_default"]
    list_editable = ["is_default"]


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = [
        "invoice_number", "customer", "status", "subtotal", "late_fee_total",
        "total_amount", "amount_paid", "balance_due", "due_date",
    ]
    list_filter = ["status", "due_date", "issued_date"]
    search_fields = [
        "invoice_number", "customer__user__first_name",
        "customer__user__last_name", "customer__user__email",
    ]
    readonly_fields = [
        "invoice_number", "subtotal", "late_fee_total", "total_amount",
        "amount_paid", "balance_due", "created_at", "updated_at",
        "stripe_payment_intent_id", "stripe_checkout_session_id",
    ]
    inlines = [InvoiceLineItemInline, PaymentInline]
    date_hierarchy = "created_at"
    actions = [
        "issue_invoices",
        "mark_written_off",
        "send_payment_reminders",
        "recalculate_totals",
    ]
    fieldsets = [
        ("Invoice", {"fields": ["invoice_number", "customer", "status", "service_plan", "appointment"]}),
        ("Amounts", {"fields": ["subtotal", "late_fee_total", "total_amount", "amount_paid", "balance_due"]}),
        ("Dates", {"fields": ["issued_date", "due_date", "paid_date"]}),
        ("Policy", {"fields": ["late_fee_policy"]}),
        ("Stripe", {"fields": ["stripe_payment_intent_id", "stripe_checkout_session_id"], "classes": ["collapse"]}),
        ("Notes", {"fields": ["notes"]}),
        ("Timestamps", {"fields": ["created_at", "updated_at"], "classes": ["collapse"]}),
    ]

    @admin.action(description="Issue selected draft invoices (draft → issued)")
    def issue_invoices(self, request, queryset):
        issued = 0
        for inv in queryset.filter(status=Invoice.STATUS_DRAFT):
            try:
                inv.transition_to(Invoice.STATUS_ISSUED)
                _send_invoice_email(inv)
                issued += 1
            except ValueError as exc:
                self.message_user(request, str(exc), level="error")
        self.message_user(request, f"Issued {issued} invoice(s).")

    @admin.action(description="Write off selected invoices")
    def mark_written_off(self, request, queryset):
        for inv in queryset:
            try:
                inv.transition_to(Invoice.STATUS_WRITTEN_OFF)
            except ValueError:
                pass
        self.message_user(request, f"Wrote off {queryset.count()} invoice(s).")

    @admin.action(description="Send payment reminder email to customers")
    def send_payment_reminders(self, request, queryset):
        sent = 0
        for inv in queryset.exclude(status__in=[Invoice.STATUS_PAID, Invoice.STATUS_WRITTEN_OFF, Invoice.STATUS_DRAFT]):
            try:
                _send_payment_reminder(inv)
                sent += 1
            except Exception:
                pass
        self.message_user(request, f"Sent {sent} reminder(s).")

    @admin.action(description="Recalculate totals from line items")
    def recalculate_totals(self, request, queryset):
        for inv in queryset:
            inv.recalculate_totals()
        self.message_user(request, f"Recalculated {queryset.count()} invoice(s).")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["invoice", "customer", "amount", "payment_method", "status", "created_at"]
    list_filter = ["status", "payment_method", "created_at"]
    search_fields = ["invoice__invoice_number", "customer__user__email", "stripe_payment_intent_id"]
    readonly_fields = ["created_at", "updated_at", "stripe_event_id"]


@admin.register(CreditNote)
class CreditNoteAdmin(admin.ModelAdmin):
    list_display = ["customer", "amount", "reason", "is_applied", "created_at"]
    list_filter = ["is_applied", "created_at"]
    search_fields = ["customer__user__email", "reason"]
    readonly_fields = ["created_at", "updated_at"]


def _send_invoice_email(invoice) -> None:
    send_mail(
        subject=f"[CleanLife] Invoice {invoice.invoice_number} — ${invoice.total_amount}",
        message=(
            f"Hi {invoice.customer.full_name},\n\n"
            f"Invoice {invoice.invoice_number} for ${invoice.total_amount} is ready.\n"
            f"Due date: {invoice.due_date}\n\n"
            f"Log in to your portal to view and pay: {settings.SITE_URL}/portal/billing/{invoice.pk}/\n\n"
            "— The CleanLife LLC Team"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invoice.customer.email],
        fail_silently=True,
    )


def _send_payment_reminder(invoice) -> None:
    send_mail(
        subject=f"[CleanLife] Payment reminder — Invoice {invoice.invoice_number}",
        message=(
            f"Hi {invoice.customer.full_name},\n\n"
            f"Invoice {invoice.invoice_number} for ${invoice.total_amount} has a balance of "
            f"${invoice.balance_due} due{' (OVERDUE)' if invoice.status == Invoice.STATUS_OVERDUE else ''}.\n\n"
            f"Pay online: {settings.SITE_URL}/portal/billing/{invoice.pk}/\n\n"
            "— The CleanLife LLC Team"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invoice.customer.email],
        fail_silently=True,
    )
