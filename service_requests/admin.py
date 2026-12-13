from django.contrib import admin

from .models import ServiceRequest


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "status",
        "priority",
        "customer",
        "technician",
        "created_at",
    )
    list_display_links = ("id", "title")
    list_filter = ("status", "priority", "technician", "created_at")
    search_fields = ("title", "description", "address", "customer__username")
    date_hierarchy = "created_at"
    # Fetch customer and technician in the same query as the list (no N+1).
    list_select_related = ("customer", "technician")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("title", "description", "address", "priority")}),
        ("Assignment", {"fields": ("status", "customer", "technician")}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )
