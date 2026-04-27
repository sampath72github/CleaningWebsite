"""
Stripe webhook event handlers.

Each handler receives the fully-constructed stripe.Event object.
Idempotency is enforced by checking Payment.stripe_event_id before writing.
"""
import logging
from decimal import Decimal

import stripe
from django.conf import settings

logger = logging.getLogger(__name__)


def handle_checkout_session_completed(event: stripe.Event) -> None:
    """
    Fired when a Stripe Checkout Session transitions to 'complete'.
    Creates a succeeded Payment record and credits the invoice.
    """
    from billing.models import Invoice, Payment
    from billing.services import apply_payment

    session = event["data"]["object"]
    invoice_id = session.get("metadata", {}).get("invoice_id")
    if not invoice_id:
        logger.warning("checkout.session.completed missing invoice_id metadata")
        return

    if Payment.objects.filter(stripe_event_id=event["id"]).exists():
        logger.info("Skipping duplicate webhook event %s", event["id"])
        return

    try:
        invoice = Invoice.objects.get(pk=invoice_id)
    except Invoice.DoesNotExist:
        logger.error("Invoice %s not found for webhook event %s", invoice_id, event["id"])
        return

    amount = Decimal(session["amount_total"]) / 100
    payment = Payment.objects.create(
        invoice=invoice,
        customer=invoice.customer,
        amount=amount,
        payment_method=Payment.METHOD_STRIPE,
        status=Payment.STATUS_SUCCEEDED,
        stripe_payment_intent_id=session.get("payment_intent", ""),
        stripe_event_id=event["id"],
    )
    apply_payment(invoice, amount, payment)
    logger.info("Processed checkout.session.completed: invoice %s paid $%s", invoice.invoice_number, amount)


def handle_payment_intent_payment_failed(event: stripe.Event) -> None:
    """
    Fired when a PaymentIntent moves to 'payment_failed'.
    Records the failure so the owner is aware.
    """
    from billing.models import Invoice, Payment

    pi = event["data"]["object"]
    if Payment.objects.filter(stripe_event_id=event["id"]).exists():
        return

    invoice = Invoice.objects.filter(stripe_payment_intent_id=pi["id"]).first()
    if not invoice:
        return

    Payment.objects.create(
        invoice=invoice,
        customer=invoice.customer,
        amount=Decimal(pi["amount"]) / 100,
        payment_method=Payment.METHOD_STRIPE,
        status=Payment.STATUS_FAILED,
        stripe_payment_intent_id=pi["id"],
        stripe_event_id=event["id"],
        notes=pi.get("last_payment_error", {}).get("message", ""),
    )
    logger.warning("Payment failed for invoice %s (PI: %s)", invoice.invoice_number, pi["id"])


def handle_charge_dispute_created(event: stripe.Event) -> None:
    """Mark the related payment as disputed when a Stripe dispute is opened."""
    from billing.models import Payment

    dispute = event["data"]["object"]
    charge_id = dispute.get("charge")
    Payment.objects.filter(stripe_charge_id=charge_id).update(
        status=Payment.STATUS_DISPUTED,
        notes=f"Dispute opened: {dispute.get('reason', 'unknown reason')}",
    )
    logger.warning("Dispute created for charge %s", charge_id)


def handle_charge_refunded(event: stripe.Event) -> None:
    """
    When a Stripe charge is refunded, mark the payment as refunded and
    re-open the invoice if it was paid.
    """
    from billing.models import Invoice, InvoiceLineItem, Payment
    from decimal import Decimal

    charge = event["data"]["object"]
    payment = Payment.objects.filter(stripe_charge_id=charge["id"]).first()
    if not payment:
        payment = Payment.objects.filter(stripe_payment_intent_id=charge.get("payment_intent", "")).first()
    if not payment:
        return

    refund_amount = Decimal(charge["amount_refunded"]) / 100
    payment.status = Payment.STATUS_REFUNDED
    payment.save(update_fields=["status", "updated_at"])

    invoice = payment.invoice
    invoice.amount_paid = max(invoice.amount_paid - refund_amount, Decimal("0.00"))
    invoice.balance_due = invoice.total_amount - invoice.amount_paid
    if invoice.status == Invoice.STATUS_PAID and invoice.balance_due > Decimal("0.00"):
        invoice.status = Invoice.STATUS_ISSUED
        invoice.paid_date = None
    invoice.save(update_fields=["amount_paid", "balance_due", "status", "paid_date", "updated_at"])
    logger.info("Refund of $%s applied to invoice %s", refund_amount, invoice.invoice_number)


EVENT_HANDLERS = {
    "checkout.session.completed": handle_checkout_session_completed,
    "payment_intent.payment_failed": handle_payment_intent_payment_failed,
    "charge.dispute.created": handle_charge_dispute_created,
    "charge.refunded": handle_charge_refunded,
}
