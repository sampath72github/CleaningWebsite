from django.contrib import admin
from core.models import ContactInquiry


@admin.register(ContactInquiry)
class ContactInquiryAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "phone", "is_resolved", "created_at"]
    list_filter = ["is_resolved", "created_at"]
    search_fields = ["name", "email", "message"]
    readonly_fields = ["created_at"]
    list_editable = ["is_resolved"]
    ordering = ["-created_at"]
    actions = ["mark_resolved"]

    @admin.action(description="Mark selected inquiries as resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(is_resolved=True)
