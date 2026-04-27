from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from accounts.models import Customer
from scheduling.models import Appointment
from billing.models import Invoice
from messaging.models import MessageThread


@login_required
def dashboard(request):
    try:
        customer = request.user.customer_profile
    except Customer.DoesNotExist:
        messages.error(request, "No customer profile found. Please contact us.")
        return redirect("core:welcome")

    upcoming = Appointment.objects.filter(
        customer=customer,
        status=Appointment.STATUS_SCHEDULED,
    ).select_related("service_type").order_by("scheduled_date", "scheduled_time")[:3]

    outstanding_invoices = Invoice.objects.filter(
        customer=customer,
        status__in=[Invoice.STATUS_ISSUED, Invoice.STATUS_PARTIALLY_PAID, Invoice.STATUS_OVERDUE],
    ).order_by("due_date")

    unread_threads = MessageThread.objects.filter(
        customer=customer,
        messages__is_read=False,
    ).exclude(messages__sender=request.user).distinct().count()

    return render(request, "portal/dashboard.html", {
        "customer": customer,
        "upcoming": upcoming,
        "outstanding_invoices": outstanding_invoices,
        "unread_count": unread_threads,
    })


@login_required
def profile_edit(request):
    customer = get_object_or_404(Customer, user=request.user)
    from accounts.forms import CustomerProfileForm
    if request.method == "POST":
        form = CustomerProfileForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("portal:dashboard")
    else:
        form = CustomerProfileForm(instance=customer)
    return render(request, "portal/profile_edit.html", {"form": form})
