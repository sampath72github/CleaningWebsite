import logging
from django.core.management.base import BaseCommand
from billing.services import generate_recurring_invoices

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Generate draft invoices for all active service plans due today or earlier."

    def handle(self, *args, **options) -> None:
        count = generate_recurring_invoices()
        self.stdout.write(self.style.SUCCESS(f"Generated {count} invoice(s)."))
