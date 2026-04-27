from decimal import Decimal
from django.db import models
from django.utils import timezone

from accounts.models import Customer


class LateFeePolicy(models.Model):
    FEE_TYPE_FLAT = "flat"
    FEE_TYPE_PERCENTAGE = "percentage"

    FEE_TYPE_CHOICES = [
        (FEE_TYPE_FLAT, "Flat Amount"),
        (FEE_TYPE_PERCENTAGE, "Percentage of Balance"),
    ]

    name = models.CharField(max_length=100)
    grace_period_days = models.PositiveIntegerField(
        default=10,
        help_text="Days after due date before late fee is applied.",
    )
    fee_type = models.CharField(max_length=20, choices=FEE_TYPE_CHOICES, default=FEE_TYPE_PERCENTAGE)
    flat_amount = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0.00"),
        help_text="Used when fee_type is 'flat'.",
    )
    percentage_rate = models.DecimalField(
        max_digits=6, decimal_places=4, default=Decimal("0.0150"),
        help_text="Monthly rate, e.g. 0.0150 = 1.5%. Used when fee_type is 'percentage'.",
    )
    compound = models.BooleanField(
        default=False,
        help_text="If True, late fees compound monthly on the unpaid balance (including prior fees).",
    )
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Late Fee Policy"
        verbose_name_plural = "Late Fee Policies"

    def __str__(self) -> str:
        marker = " [default]" if self.is_default else ""
        if self.fee_type == self.FEE_TYPE_FLAT:
            return f"{self.name} — ${self.flat_amount} flat after {self.grace_period_days}d{marker}"
        return f"{self.name} — {float(self.percentage_rate * 100):.2f}%/mo after {self.grace_period_days}d{marker}"

    def save(self, *args, **kwargs) -> None:
        if self.is_default:
            LateFeePolicy.objects.exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)


class Invoice(models.Model):
    STATUS_DRAFT = "draft"
    STATUS_ISSUED = "issued"
    STATUS_PARTIALLY_PAID = "partially_paid"
    STATUS_PAID = "paid"
    STATUS_OVERDUE = "overdue"
    STATUS_WRITTEN_OFF = "written_off"

    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_ISSUED, "Issued"),
        (STATUS_PARTIALLY_PAID, "Partially Paid"),
        (STATUS_PAID, "Paid"),
        (STATUS_OVERDUE, "Overdue"),
        (STATUS_WRITTEN_OFF, "Written Off"),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="invoices")
    service_plan = models.ForeignKey(
        "scheduling.ServicePlan", on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices"
    )
    appointment = models.ForeignKey(
        "scheduling.Appointment", on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices"
    )
    invoice_number = models.CharField(max_length=50, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    late_fee_total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    balance_due = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    late_fee_policy = models.ForeignKey(
        LateFeePolicy, on_delete=models.SET_NULL, null=True, blank=True
    )
    issued_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    paid_date = models.DateField(null=True, blank=True)

    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    stripe_checkout_session_id = models.CharField(max_length=255, blank=True)

    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.invoice_number} — {self.customer} ({self.get_status_display()})"

    def save(self, *args, **kwargs) -> None:
        if not self.invoice_number:
            self.invoice_number = self._generate_invoice_number()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_invoice_number() -> str:
        from django.utils.timezone import now
        year = now().year
        count = Invoice.objects.filter(created_at__year=year).count() + 1
        return f"CL-{year}-{count:04d}"

    def recalculate_totals(self) -> None:
        """Recompute subtotal, late_fee_total, total_amount, balance_due from line items."""
        service_total = sum(
            li.total for li in self.line_items.filter(item_type="service")
        ) or Decimal("0.00")
        fee_total = sum(
            li.total for li in self.line_items.filter(item_type="late_fee")
        ) or Decimal("0.00")
        credit_total = sum(
            li.total for li in self.line_items.filter(item_type="credit")
        ) or Decimal("0.00")
        proration_total = sum(
            li.total for li in self.line_items.filter(item_type="proration")
        ) or Decimal("0.00")

        self.subtotal = service_total + proration_total
        self.late_fee_total = fee_total
        self.total_amount = self.subtotal + self.late_fee_total - credit_total
        self.balance_due = max(self.total_amount - self.amount_paid, Decimal("0.00"))
        self.save(update_fields=["subtotal", "late_fee_total", "total_amount", "balance_due", "updated_at"])

    def transition_to(self, new_status: str) -> None:
        """Apply a status transition with basic guard logic."""
        allowed: dict[str, list[str]] = {
            self.STATUS_DRAFT: [self.STATUS_ISSUED, self.STATUS_WRITTEN_OFF],
            self.STATUS_ISSUED: [self.STATUS_PARTIALLY_PAID, self.STATUS_PAID, self.STATUS_OVERDUE, self.STATUS_WRITTEN_OFF],
            self.STATUS_PARTIALLY_PAID: [self.STATUS_PAID, self.STATUS_OVERDUE, self.STATUS_WRITTEN_OFF],
            self.STATUS_OVERDUE: [self.STATUS_PAID, self.STATUS_PARTIALLY_PAID, self.STATUS_WRITTEN_OFF],
            self.STATUS_PAID: [],
            self.STATUS_WRITTEN_OFF: [],
        }
        if new_status not in allowed.get(self.status, []):
            raise ValueError(f"Cannot transition invoice from '{self.status}' to '{new_status}'.")
        self.status = new_status
        if new_status == self.STATUS_ISSUED and not self.issued_date:
            self.issued_date = timezone.now().date()
        if new_status == self.STATUS_PAID:
            self.paid_date = timezone.now().date()
            self.balance_due = Decimal("0.00")
        self.save()


class InvoiceLineItem(models.Model):
    ITEM_SERVICE = "service"
    ITEM_LATE_FEE = "late_fee"
    ITEM_CREDIT = "credit"
    ITEM_PRORATION = "proration"

    ITEM_TYPE_CHOICES = [
        (ITEM_SERVICE, "Service"),
        (ITEM_LATE_FEE, "Late Fee"),
        (ITEM_CREDIT, "Credit"),
        (ITEM_PRORATION, "Proration Adjustment"),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="line_items")
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    item_type = models.CharField(max_length=20, choices=ITEM_TYPE_CHOICES, default=ITEM_SERVICE)

    def save(self, *args, **kwargs) -> None:
        self.total = (self.quantity * self.unit_price).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.invoice.invoice_number} — {self.description} (${self.total})"


class Payment(models.Model):
    METHOD_STRIPE = "stripe"
    METHOD_CASH = "cash"
    METHOD_CHECK = "check"
    METHOD_OTHER = "other"

    METHOD_CHOICES = [
        (METHOD_STRIPE, "Stripe"),
        (METHOD_CASH, "Cash"),
        (METHOD_CHECK, "Check"),
        (METHOD_OTHER, "Other"),
    ]

    STATUS_PENDING = "pending"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_REFUNDED = "refunded"
    STATUS_DISPUTED = "disputed"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_FAILED, "Failed"),
        (STATUS_REFUNDED, "Refunded"),
        (STATUS_DISPUTED, "Disputed"),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_STRIPE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    stripe_charge_id = models.CharField(max_length=255, blank=True)
    stripe_event_id = models.CharField(max_length=255, blank=True, db_index=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"${self.amount} — {self.invoice.invoice_number} ({self.get_status_display()})"


class CreditNote(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="credit_notes")
    source_invoice = models.ForeignKey(
        Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name="issued_credits"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField()
    applied_to_invoice = models.ForeignKey(
        Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name="applied_credits"
    )
    is_applied = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Credit ${self.amount} — {self.customer} ({'applied' if self.is_applied else 'unapplied'})"
