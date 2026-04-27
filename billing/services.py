"""
Billing business logic: invoice generation, late-fee application, proration,
payment application, and Stripe checkout session creation.
"""
import logging
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import stripe
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

TWO_PLACES = Decimal("0.01")


# ---------------------------------------------------------------------------
# Invoice generation
# ---------------------------------------------------------------------------

def create_invoice_for_plan(service_plan):
    """
    Generate a DRAFT invoice for one billing cycle of a ServicePlan.
    Attaches the owner's default LateFeePolicy, sets due_date to 30 days out.
    """
    from billing.models import Invoice, InvoiceLineItem, LateFeePolicy

    policy = LateFeePolicy.objects.filter(is_default=True).first()
    today = timezone.now().date()

    invoice = Invoice.objects.create(
        customer=service_plan.customer,
        service_plan=service_plan,
        status=Invoice.STATUS_DRAFT,
        late_fee_policy=policy,
        due_date=today + timedelta(days=30),
    )
    InvoiceLineItem.objects.create(
        invoice=invoice,
        description=f"{service_plan.service_type.name} — {service_plan.get_frequency_display()}",
        quantity=Decimal("1.00"),
        unit_price=service_plan.price,
        item_type=InvoiceLineItem.ITEM_SERVICE,
    )
    invoice.recalculate_totals()
    logger.info("Created invoice %s for plan %s", invoice.invoice_number, service_plan.pk)
    return invoice


def generate_recurring_invoices() -> int:
    """
    Called by the `generate_recurring_invoices` management command.
    Creates DRAFT invoices for every active ServicePlan whose next_invoice_date
    is today or in the past, then advances next_invoice_date.
    Returns the count of invoices created.
    """
    from scheduling.models import ServicePlan
    today = timezone.now().date()
    plans = ServicePlan.objects.filter(
        is_active=True,
        next_invoice_date__lte=today,
    ).select_related("customer", "service_type")

    created = 0
    for plan in plans:
        try:
            create_invoice_for_plan(plan)
            _advance_next_invoice_date(plan)
            created += 1
        except Exception:
            logger.exception("Failed to generate invoice for plan %s", plan.pk)
    return created


def _advance_next_invoice_date(plan) -> None:
    if plan.frequency == plan.FREQUENCY_WEEKLY:
        plan.next_invoice_date += timedelta(weeks=1)
    elif plan.frequency == plan.FREQUENCY_BIWEEKLY:
        plan.next_invoice_date += timedelta(weeks=2)
    elif plan.frequency == plan.FREQUENCY_MONTHLY:
        plan.next_invoice_date += relativedelta(months=1)
    elif plan.frequency == plan.FREQUENCY_ONE_TIME:
        plan.is_active = False
    plan.save(update_fields=["next_invoice_date", "is_active"])


# ---------------------------------------------------------------------------
# Late fees
# ---------------------------------------------------------------------------

def calculate_late_fee_amount(invoice) -> Decimal:
    """
    Return the late-fee amount owed as of today for a given invoice.
    Does NOT write to the database.

    Logic:
      1. Find the applicable policy (invoice-level or default).
      2. Skip if within grace period.
      3. Flat fee: return flat_amount regardless of balance.
      4. Percentage fee (non-compounding): (balance_due × rate × whole_months_overdue).
      5. Percentage fee (compounding): balance_due × ((1 + rate) ^ months) − balance_due.
    """
    from billing.models import LateFeePolicy

    policy = invoice.late_fee_policy or LateFeePolicy.objects.filter(is_default=True).first()
    if not policy or not invoice.due_date:
        return Decimal("0.00")

    today = timezone.now().date()
    days_overdue = (today - invoice.due_date).days
    if days_overdue <= policy.grace_period_days:
        return Decimal("0.00")

    if policy.fee_type == LateFeePolicy.FEE_TYPE_FLAT:
        return policy.flat_amount

    # Percentage-based
    months_overdue = max(1, days_overdue // 30)
    base = invoice.balance_due

    if policy.compound:
        fee = base * ((1 + policy.percentage_rate) ** months_overdue) - base
    else:
        fee = base * policy.percentage_rate * months_overdue

    return fee.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def apply_late_fees_to_overdue_invoices() -> int:
    """
    Called by the `apply_late_fees` management command.
    Adds a late-fee line item to each qualifying invoice and recalculates totals.
    Returns count of invoices updated.
    """
    from billing.models import Invoice, InvoiceLineItem

    candidates = Invoice.objects.filter(
        status__in=[Invoice.STATUS_ISSUED, Invoice.STATUS_PARTIALLY_PAID, Invoice.STATUS_OVERDUE],
        balance_due__gt=Decimal("0.00"),
    ).select_related("late_fee_policy", "customer")

    updated = 0
    today = timezone.now().date()

    for invoice in candidates:
        fee_amount = calculate_late_fee_amount(invoice)
        if fee_amount <= Decimal("0.00"):
            continue

        # Avoid double-charging: only add if no late-fee line item was added today
        already_charged_today = invoice.line_items.filter(
            item_type=InvoiceLineItem.ITEM_LATE_FEE,
            invoice__updated_at__date=today,
        ).exists()
        if already_charged_today:
            continue

        InvoiceLineItem.objects.create(
            invoice=invoice,
            description=f"Late fee ({today})",
            quantity=Decimal("1.00"),
            unit_price=fee_amount,
            item_type=InvoiceLineItem.ITEM_LATE_FEE,
        )
        if invoice.status != Invoice.STATUS_OVERDUE:
            invoice.status = Invoice.STATUS_OVERDUE
        invoice.recalculate_totals()
        updated += 1
        logger.info("Applied late fee $%s to invoice %s", fee_amount, invoice.invoice_number)

    return updated


# ---------------------------------------------------------------------------
# Proration
# ---------------------------------------------------------------------------

def calculate_proration_adjustment(service_plan, new_price: Decimal, change_date: date) -> Decimal:
    """
    Compute the net proration charge (positive) or credit (negative) when a
    customer's service plan price changes mid-cycle.

    Formula (monthly plans):
        days_remaining = days_in_month − day_of_month
        adjustment = (new_daily_rate − old_daily_rate) × days_remaining

    Weekly/bi-weekly plans use a 7-day cycle.
    """
    freq = service_plan.frequency
    old_price = service_plan.price

    if freq in (service_plan.FREQUENCY_WEEKLY, service_plan.FREQUENCY_BIWEEKLY):
        cycle_days = 7 if freq == service_plan.FREQUENCY_WEEKLY else 14
        day_in_cycle = (change_date - service_plan.start_date).days % cycle_days
        days_remaining = cycle_days - day_in_cycle
    else:
        days_in_month = monthrange(change_date.year, change_date.month)[1]
        days_remaining = days_in_month - change_date.day
        cycle_days = days_in_month

    if cycle_days == 0 or days_remaining <= 0:
        return Decimal("0.00")

    old_daily = old_price / Decimal(cycle_days)
    new_daily = new_price / Decimal(cycle_days)
    adjustment = (new_daily - old_daily) * Decimal(days_remaining)
    return adjustment.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Payment application
# ---------------------------------------------------------------------------

def apply_payment(invoice, amount: Decimal, payment) -> None:
    """
    Credit `amount` against the invoice and transition its status accordingly.
    Called after a Payment record with status=succeeded is persisted.
    """
    invoice.amount_paid = (invoice.amount_paid + amount).quantize(TWO_PLACES)
    invoice.balance_due = max(invoice.total_amount - invoice.amount_paid, Decimal("0.00"))

    if invoice.balance_due == Decimal("0.00"):
        invoice.status = "paid"
        invoice.paid_date = timezone.now().date()
    elif invoice.amount_paid > Decimal("0.00"):
        if invoice.status not in ("paid", "written_off"):
            invoice.status = "partially_paid"

    invoice.save(update_fields=["amount_paid", "balance_due", "status", "paid_date", "updated_at"])
    logger.info(
        "Applied payment %s ($%s) to invoice %s; balance_due now $%s",
        payment.pk, amount, invoice.invoice_number, invoice.balance_due,
    )


def apply_credit_note(credit_note, invoice) -> None:
    """
    Apply an unapplied CreditNote to an invoice by creating a credit line item.
    """
    from billing.models import InvoiceLineItem

    if credit_note.is_applied:
        raise ValueError("CreditNote is already applied.")

    amount = min(credit_note.amount, invoice.balance_due)
    InvoiceLineItem.objects.create(
        invoice=invoice,
        description=f"Credit note applied (ref: CN-{credit_note.pk})",
        quantity=Decimal("1.00"),
        unit_price=amount,
        item_type=InvoiceLineItem.ITEM_CREDIT,
    )
    invoice.recalculate_totals()
    credit_note.applied_to_invoice = invoice
    credit_note.is_applied = True
    credit_note.save(update_fields=["applied_to_invoice", "is_applied", "updated_at"])
    logger.info("Applied credit note %s ($%s) to invoice %s", credit_note.pk, amount, invoice.invoice_number)


# ---------------------------------------------------------------------------
# Stripe Checkout
# ---------------------------------------------------------------------------

def create_stripe_checkout_session(invoice, success_url: str, cancel_url: str) -> str:
    """
    Create a Stripe Checkout Session for the outstanding balance on an invoice.
    Returns the Checkout Session URL to redirect the customer to.
    """
    stripe.api_key = settings.STRIPE_SECRET_KEY

    amount_cents = int((invoice.balance_due * 100).to_integral_value())
    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        line_items=[
            {
                "price_data": {
                    "currency": "usd",
                    "unit_amount": amount_cents,
                    "product_data": {
                        "name": f"Invoice {invoice.invoice_number}",
                        "description": f"CleanLife LLC — {invoice.customer.full_name}",
                    },
                },
                "quantity": 1,
            }
        ],
        mode="payment",
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={
            "invoice_id": str(invoice.pk),
            "invoice_number": invoice.invoice_number,
            "customer_id": str(invoice.customer.pk),
        },
        customer_email=invoice.customer.email,
    )

    invoice.stripe_checkout_session_id = session.id
    invoice.save(update_fields=["stripe_checkout_session_id", "updated_at"])
    return session.url
