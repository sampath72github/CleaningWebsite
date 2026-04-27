import logging
from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from billing.models import Invoice

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send payment reminder emails to customers with overdue or outstanding invoices."

    def handle(self, *args, **options) -> None:
        invoices = Invoice.objects.filter(
            status__in=[Invoice.STATUS_OVERDUE, Invoice.STATUS_ISSUED, Invoice.STATUS_PARTIALLY_PAID],
        ).select_related("customer__user")

        sent = 0
        for inv in invoices:
            try:
                send_mail(
                    subject=f"[CleanLife] Payment reminder — Invoice {inv.invoice_number}",
                    message=(
                        f"Hi {inv.customer.full_name},\n\n"
                        f"Invoice {inv.invoice_number} has a balance of ${inv.balance_due} "
                        f"due{' (OVERDUE)' if inv.status == Invoice.STATUS_OVERDUE else ''}.\n\n"
                        f"Pay online: {settings.SITE_URL}/portal/billing/{inv.pk}/\n\n"
                        "— The CleanLife LLC Team"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[inv.customer.email],
                    fail_silently=False,
                )
                sent += 1
            except Exception as exc:
                logger.error("Failed to send reminder for invoice %s: %s", inv.invoice_number, exc)

        self.stdout.write(self.style.SUCCESS(f"Sent {sent} payment reminder(s)."))
