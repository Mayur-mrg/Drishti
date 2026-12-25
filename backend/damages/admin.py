from django.contrib import admin

from .models import Damage


@admin.register(Damage)
class DamageAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "damage_type",
        "severity",
        "status",
        "location_name",
        "reported_by",
        "assigned_to",
        "detection_source",
        "created_at",
    )
    list_filter = ("status", "damage_type", "severity", "detection_source")
    search_fields = ("location_name", "description", "review_notes", "reported_by__username")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)
