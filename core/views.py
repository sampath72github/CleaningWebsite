from django.shortcuts import render, redirect
from django.contrib import messages

from core.forms import ContactForm
from scheduling.models import ServiceType


def welcome(request):
    services = ServiceType.objects.filter(is_active=True).order_by("display_order")
    form = ContactForm()
    return render(request, "core/welcome.html", {"services": services, "form": form})


def contact_submit(request):
    if request.method != "POST":
        return redirect("core:welcome")
    form = ContactForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Thanks! We'll be in touch within one business day.")
        return redirect("core:welcome")
    services = ServiceType.objects.filter(is_active=True).order_by("display_order")
    return render(request, "core/welcome.html", {"services": services, "form": form})
