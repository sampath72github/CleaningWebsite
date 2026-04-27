from django.contrib import admin
from django.core.mail import send_mail
from django.conf import settings

from messaging.models import MessageThread, Message


class MessageInline(admin.StackedInline):
    model = Message
    extra = 1
    fields = ["sender", "body", "is_read", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(MessageThread)
class MessageThreadAdmin(admin.ModelAdmin):
    list_display = ["customer", "subject", "is_resolved", "message_count", "updated_at"]
    list_filter = ["is_resolved", "updated_at"]
    search_fields = ["customer__user__first_name", "customer__user__last_name", "subject"]
    readonly_fields = ["created_at", "updated_at"]
    inlines = [MessageInline]
    actions = ["mark_resolved", "reply_and_resolve"]

    def message_count(self, obj) -> int:
        return obj.messages.count()
    message_count.short_description = "Messages"

    @admin.action(description="Mark selected threads as resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(is_resolved=True)

    @admin.action(description="Send owner reply via inline, then resolve")
    def reply_and_resolve(self, request, queryset):
        """Placeholder — actual replies are done via the inline Message form."""
        queryset.update(is_resolved=True)
        self.message_user(request, "Threads marked resolved. Use the inline to add reply messages.")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["sender", "thread", "is_read", "created_at"]
    list_filter = ["is_read", "created_at"]
    readonly_fields = ["created_at"]
