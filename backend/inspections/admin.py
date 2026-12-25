from django.contrib import admin

from .models import Inspection


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "damage",
        "inspector",
        "assigned_by",
        "status",
        "scheduled_date",
        "inspected_at",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = (
        "damage__location_name",
        "inspector__username",
        "findings",
        "recommended_action",
    )
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)
