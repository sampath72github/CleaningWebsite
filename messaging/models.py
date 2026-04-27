from django.conf import settings
from django.db import models

from accounts.models import Customer


class MessageThread(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="threads")
    subject = models.CharField(max_length=255)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.customer} — {self.subject}"

    @property
    def unread_count_for_owner(self) -> int:
        return self.messages.filter(is_read=False).exclude(sender=self.customer.user).count()

    @property
    def last_message(self):
        return self.messages.order_by("-created_at").first()


class Message(models.Model):
    thread = models.ForeignKey(MessageThread, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages")
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"From {self.sender.email} in '{self.thread.subject}' at {self.created_at:%Y-%m-%d %H:%M}"
