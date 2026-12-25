from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from accounts.models import User


class Inspection(models.Model):
    """Represents a field inspection linked to a Damage report."""

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    damage = models.ForeignKey(
        "damages.Damage",
        on_delete=models.PROTECT,
        related_name="inspections",
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="inspections",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_inspections",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    scheduled_date = models.DateTimeField(null=True, blank=True)
    inspected_at = models.DateTimeField(null=True, blank=True)
    findings = models.TextField(blank=True, default="")
    recommended_action = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="inspections_status_idx"),
            models.Index(
                fields=["damage", "created_at"], name="inspections_dmg_created_idx"
            ),
            models.Index(
                fields=["inspector", "status"], name="inspections_insp_status_idx"
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}

        if self.inspector_id is not None and self.inspector.role != User.Role.INSPECTOR:
            errors["inspector"] = "Assigned inspector must have the INSPECTOR role."

        if (
            self.assigned_by_id is not None
            and self.assigned_by.role != User.Role.ADMIN
        ):
            errors["assigned_by"] = "Assigner must have the ADMIN role."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.status == self.Status.COMPLETED and self.inspected_at is None:
            self.inspected_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Inspection #{self.pk} - Damage #{self.damage_id} ({self.status})"
