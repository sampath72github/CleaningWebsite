import json
import logging
from decimal import Decimal

import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.db.models import Sum, Count, Q

from accounts.models import Customer
from billing.models import Invoice, Payment, CreditNote, LateFeePolicy
from billing.services import create_stripe_checkout_session
from billing.webhooks import EVENT_HANDLERS

logger = logging.getLogger(__name__)


@login_required
def invoice_list(request):
    customer = get_object_or_404(Customer, user=request.user)
    invoices = Invoice.objects.filter(customer=customer).order_by("-created_at")
    return render(request, "billing/invoice_list.html", {"invoices": invoices})


@login_required
def invoice_detail(request, pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    invoice = get_object_or_404(Invoice, pk=pk, customer=customer)
    return render(request, "billing/invoice_detail.html", {
        "invoice": invoice,
        "line_items": invoice.line_items.all(),
        "payments": invoice.payments.filter(status=Payment.STATUS_SUCCEEDED),
    })


@login_required
def checkout_start(request, pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    invoice = get_object_or_404(Invoice, pk=pk, customer=customer)

    if invoice.status == Invoice.STATUS_PAID:
        messages.info(request, "This invoice is already paid.")
        return redirect("billing:invoice_detail", pk=pk)
    if invoice.balance_due <= Decimal("0.00"):
        messages.info(request, "No balance due on this invoice.")
        return redirect("billing:invoice_detail", pk=pk)

    success_url = request.build_absolute_uri(f"/portal/billing/{pk}/payment-success/")
    cancel_url = request.build_absolute_uri(f"/portal/billing/{pk}/")

    try:
        checkout_url = create_stripe_checkout_session(invoice, success_url, cancel_url)
    except Exception as exc:
        logger.error("Stripe checkout creation failed for invoice %s: %s", pk, exc)
        messages.error(request, "Payment service temporarily unavailable. Please try again.")
        return redirect("billing:invoice_detail", pk=pk)

    return redirect(checkout_url)


@login_required
def payment_success(request, pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    invoice = get_object_or_404(Invoice, pk=pk, customer=customer)
    return render(request, "billing/payment_success.html", {"invoice": invoice})


@csrf_exempt
@require_POST
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE", "")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except stripe.error.SignatureVerificationError:
        logger.warning("Invalid Stripe webhook signature")
        return HttpResponse(status=400)
    except Exception as exc:
        logger.error("Webhook parse error: %s", exc)
        return HttpResponse(status=400)

    handler = EVENT_HANDLERS.get(event["type"])
    if handler:
        try:
            handler(event)
        except Exception as exc:
            logger.exception("Webhook handler error for event %s: %s", event["type"], exc)
            return HttpResponse(status=500)

    return HttpResponse(status=200)


def financial_dashboard(request):
    """Custom admin view: financial overview."""
    today = timezone.now().date()
    month_start = today.replace(day=1)

    revenue_mtd = (
        Payment.objects.filter(status=Payment.STATUS_SUCCEEDED, created_at__date__gte=month_start)
        .aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    )
    revenue_ytd = (
        Payment.objects.filter(status=Payment.STATUS_SUCCEEDED, created_at__year=today.year)
        .aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    )
    outstanding = (
        Invoice.objects.filter(status__in=[Invoice.STATUS_ISSUED, Invoice.STATUS_PARTIALLY_PAID])
        .aggregate(total=Sum("balance_due"))["total"] or Decimal("0.00")
    )
    overdue_invoices = Invoice.objects.filter(status=Invoice.STATUS_OVERDUE).select_related("customer")
    recent_payments = Payment.objects.filter(
        status=Payment.STATUS_SUCCEEDED
    ).select_related("invoice", "customer").order_by("-created_at")[:10]

    invoice_status_counts = {
        row["status"]: row["count"]
        for row in Invoice.objects.values("status").annotate(count=Count("id"))
    }

    return render(request, "admin/financial_dashboard.html", {
        "title": "Financial Dashboard",
        "revenue_mtd": revenue_mtd,
        "revenue_ytd": revenue_ytd,
        "outstanding": outstanding,
        "overdue_invoices": overdue_invoices,
        "recent_payments": recent_payments,
        "invoice_status_counts": invoice_status_counts,
        "today": today,
    })
