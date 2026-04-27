from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404

from accounts.models import Customer
from messaging.models import MessageThread, Message
from messaging.forms import NewThreadForm, ReplyForm


@login_required
def inbox(request):
    customer = get_object_or_404(Customer, user=request.user)
    threads = MessageThread.objects.filter(customer=customer).prefetch_related("messages").order_by("-updated_at")
    return render(request, "messaging/inbox.html", {"threads": threads})


@login_required
def thread_detail(request, pk: int):
    customer = get_object_or_404(Customer, user=request.user)
    thread = get_object_or_404(MessageThread, pk=pk, customer=customer)

    # Mark owner messages as read
    thread.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)

    if request.method == "POST":
        form = ReplyForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.thread = thread
            msg.sender = request.user
            msg.save()
            thread.save()  # bumps updated_at
            if request.htmx:
                msgs = thread.messages.all()
                return render(request, "messaging/_message_list.html", {
                    "thread": thread,
                    "messages_list": msgs,
                    "form": ReplyForm(),
                })
            return redirect("messaging:thread_detail", pk=pk)
    else:
        form = ReplyForm()

    return render(request, "messaging/thread_detail.html", {
        "thread": thread,
        "messages_list": thread.messages.all(),
        "form": form,
    })


@login_required
def new_thread(request):
    customer = get_object_or_404(Customer, user=request.user)
    if request.method == "POST":
        form = NewThreadForm(request.POST)
        if form.is_valid():
            thread = MessageThread.objects.create(
                customer=customer,
                subject=form.cleaned_data["subject"],
            )
            Message.objects.create(
                thread=thread,
                sender=request.user,
                body=form.cleaned_data["body"],
            )
            messages.success(request, "Message sent to CleanLife LLC.")
            return redirect("messaging:thread_detail", pk=thread.pk)
    else:
        form = NewThreadForm()
    return render(request, "messaging/new_thread.html", {"form": form})
