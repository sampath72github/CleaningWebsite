import logging
from django.core.management.base import BaseCommand
from billing.services import apply_late_fees_to_overdue_invoices

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Apply late fees to all overdue invoices past their grace period."

    def handle(self, *args, **options) -> None:
        count = apply_late_fees_to_overdue_invoices()
        self.stdout.write(self.style.SUCCESS(f"Applied late fees to {count} invoice(s)."))
