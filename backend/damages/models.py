from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from accounts.models import User


class Damage(models.Model):
    """Represents a road/infrastructure damage report in Drishti."""

    class DamageType(models.TextChoices):
        POTHOLE = "POTHOLE", "Pothole"
        SIGNIFICANT_CRACK = "SIGNIFICANT_CRACK", "Significant Crack"

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        REPAIR_IN_PROGRESS = "REPAIR_IN_PROGRESS", "Repair In Progress"
        REPAIRED = "REPAIRED", "Repaired"

    class DetectionSource(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        AI_MODEL = "AI_MODEL", "AI Model"

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reported_damages",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_damages",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_damages",
    )

    damage_type = models.CharField(
        max_length=32,
        choices=DamageType.choices,
    )
    severity = models.CharField(
        max_length=16,
        choices=Severity.choices,
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )

    image = models.ImageField(
        upload_to="damages/",
        null=True,
        blank=True,
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("-90.000000")),
            MaxValueValidator(Decimal("90.000000")),
        ],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal("-180.000000")),
            MaxValueValidator(Decimal("180.000000")),
        ],
    )
    location_name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")

    ai_confidence = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
    )
    detection_source = models.CharField(
        max_length=20,
        choices=DetectionSource.choices,
        default=DetectionSource.MANUAL,
    )
    review_notes = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="damages_status_idx"),
            models.Index(fields=["damage_type"], name="damages_type_idx"),
            models.Index(fields=["severity"], name="damages_severity_idx"),
            models.Index(fields=["created_at"], name="damages_created_at_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}

        if (self.latitude is None) != (self.longitude is None):
            errors["latitude"] = "Both latitude and longitude must be provided together."
            errors["longitude"] = "Both latitude and longitude must be provided together."

        if self.assigned_to is not None and self.assigned_to.role != User.Role.INSPECTOR:
            errors["assigned_to"] = "Assigned user must have the INSPECTOR role."

        if self.reviewed_by is not None and self.reviewed_by.role != User.Role.ADMIN:
            errors["reviewed_by"] = "Reviewer must have the ADMIN role."

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.get_damage_type_display()} ({self.severity}) - {self.status}"
