from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from accounts.models import Customer, TeamMember
from scheduling.models import ServicePlan


class ServicePlanInline(admin.TabularInline):
    model = ServicePlan
    extra = 0
    fields = ["service_type", "frequency", "price", "is_active", "next_invoice_date"]
    readonly_fields = ["created_at"] if False else []
    show_change_link = True


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["full_name", "email", "phone", "city", "zip_code", "is_active", "created_at"]
    list_filter = ["is_active", "city", "state"]
    search_fields = ["user__first_name", "user__last_name", "user__email", "phone", "address"]
    readonly_fields = ["created_at", "updated_at", "stripe_customer_id"]
    inlines = [ServicePlanInline]
    fieldsets = [
        ("Account", {"fields": ["user", "is_active", "stripe_customer_id"]}),
        ("Contact", {"fields": ["phone", "address", "city", "state", "zip_code"]}),
        ("Notes", {"fields": ["notes"]}),
        ("Timestamps", {"fields": ["created_at", "updated_at"], "classes": ["collapse"]}),
    ]
    actions = ["deactivate_customers", "activate_customers"]

    @admin.action(description="Deactivate selected customers")
    def deactivate_customers(self, request, queryset):
        queryset.update(is_active=False)

    @admin.action(description="Activate selected customers")
    def activate_customers(self, request, queryset):
        queryset.update(is_active=True)


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ["__str__", "phone", "email", "hire_date", "is_active"]
    list_filter = ["is_active", "hire_date"]
    search_fields = ["first_name", "last_name", "email", "phone"]
    readonly_fields = ["created_at"]
    fieldsets = [
        ("Personal", {"fields": ["first_name", "last_name", "phone", "email"]}),
        ("Employment", {"fields": ["hire_date", "is_active", "notes"]}),
        ("Timestamps", {"fields": ["created_at"], "classes": ["collapse"]}),
    ]
