import calendar
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from accounts.models import Customer
from scheduling.models import Appointment, ScheduleChangeRequest, Feedback
from scheduling.forms import ScheduleChangeRequestForm, FeedbackForm


@login_required
def schedule_list(request):
    customer = get_object_or_404(Customer, user=request.user)
    upcoming = Appointment.objects.filter(
        customer=customer,
        scheduled_date__gte=timezone.now().date(),
    ).exclude(status=Appointment.STATUS_CANCELLED).select_related("service_type").prefetch_related("assigned_team").order_by("scheduled_date")

    past = Appointment.objects.filter(
        customer=customer,
        scheduled_date__lt=timezone.now().date(),
    ).select_related("service_type").order_by("-scheduled_date")[:10]

    return render(request, "scheduling/schedule_list.html", {
        "upcoming": upcoming,
        "past": past,
    })


@login_required
def change_request_create(request, appointment_pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    appointment = get_object_or_404(Appointment, pk=appointment_pk, customer=customer)

    if request.method == "POST":
        form = ScheduleChangeRequestForm(request.POST)
        if form.is_valid():
            req = form.save(commit=False)
            req.appointment = appointment
            req.customer = customer
            req.save()
            _notify_owner_of_change_request(req)
            messages.success(request, "Your reschedule request has been submitted.")
            return redirect("scheduling:schedule_list")
    else:
        form = ScheduleChangeRequestForm()

    return render(request, "scheduling/change_request_form.html", {
        "form": form,
        "appointment": appointment,
    })


@login_required
def feedback_create(request, appointment_pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    appointment = get_object_or_404(
        Appointment, pk=appointment_pk, customer=customer, status=Appointment.STATUS_COMPLETED
    )
    if hasattr(appointment, "feedback"):
        messages.info(request, "You've already submitted feedback for this cleaning.")
        return redirect("scheduling:schedule_list")

    if request.method == "POST":
        form = FeedbackForm(request.POST)
        if form.is_valid():
            fb = form.save(commit=False)
            fb.appointment = appointment
            fb.customer = customer
            fb.save()
            messages.success(request, "Thank you for your feedback!")
            return redirect("scheduling:schedule_list")
    else:
        form = FeedbackForm()

    return render(request, "scheduling/feedback_form.html", {
        "form": form,
        "appointment": appointment,
    })


def schedule_calendar(request):
    """Custom admin view: monthly calendar of all appointments."""
    today = date.today()
    year = int(request.GET.get("year", today.year))
    month = int(request.GET.get("month", today.month))

    cal = calendar.monthcalendar(year, month)
    month_start = date(year, month, 1)
    if month == 12:
        month_end = date(year + 1, 1, 1)
    else:
        month_end = date(year, month + 1, 1)

    appointments = Appointment.objects.filter(
        scheduled_date__gte=month_start,
        scheduled_date__lt=month_end,
    ).select_related("customer__user", "service_type").prefetch_related("assigned_team").order_by("scheduled_time")

    appt_by_day: dict[int, list] = {}
    for appt in appointments:
        day = appt.scheduled_date.day
        appt_by_day.setdefault(day, []).append(appt)

    prev_month = month - 1 if month > 1 else 12
    prev_year = year if month > 1 else year - 1
    next_month = month + 1 if month < 12 else 1
    next_year = year if month < 12 else year + 1

    return render(request, "admin/schedule_calendar.html", {
        "title": f"Schedule Calendar — {calendar.month_name[month]} {year}",
        "cal": cal,
        "year": year,
        "month": month,
        "month_name": calendar.month_name[month],
        "appt_by_day": appt_by_day,
        "today": today,
        "prev_year": prev_year,
        "prev_month": prev_month,
        "next_year": next_year,
        "next_month": next_month,
        "day_names": list(calendar.day_abbr),
    })


def _notify_owner_of_change_request(change_request) -> None:
    from django.core.mail import send_mail
    from django.conf import settings
    try:
        send_mail(
            subject=f"[CleanLife] Reschedule request from {change_request.customer.full_name}",
            message=(
                f"{change_request.customer.full_name} has requested to reschedule their "
                f"{change_request.appointment.scheduled_date} appointment to "
                f"{change_request.requested_date} at {change_request.requested_time}.\n\n"
                f"Reason: {change_request.reason}\n\n"
                f"Review it at {settings.SITE_URL}/admin/scheduling/schedulechangerequest/{change_request.pk}/change/"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[settings.OWNER_EMAIL],
            fail_silently=True,
        )
    except Exception:
        pass
