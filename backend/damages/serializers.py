from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Damage

User = get_user_model()

VALID_STATUS_TRANSITIONS = {
    Damage.Status.PENDING: {
        Damage.Status.UNDER_REVIEW,
        Damage.Status.VERIFIED,
        Damage.Status.REJECTED,
    },
    Damage.Status.UNDER_REVIEW: {
        Damage.Status.VERIFIED,
        Damage.Status.REJECTED,
    },
    Damage.Status.VERIFIED: {
        Damage.Status.REPAIR_IN_PROGRESS,
        Damage.Status.REPAIRED,
    },
    Damage.Status.REPAIR_IN_PROGRESS: {
        Damage.Status.REPAIRED,
    },
    Damage.Status.REJECTED: set(),
    Damage.Status.REPAIRED: set(),
}


def _validate_gps_pair(attrs, instance=None):
    lat = attrs.get("latitude", instance.latitude if instance else None)
    lon = attrs.get("longitude", instance.longitude if instance else None)
    if (lat is None) != (lon is None):
        raise serializers.ValidationError(
            "Both latitude and longitude must be provided together."
        )


class DamageSerializer(serializers.ModelSerializer):
    """Read serializer for Damage records."""

    reported_by_username = serializers.CharField(
        source="reported_by.username", read_only=True
    )
    assigned_to_username = serializers.CharField(
        source="assigned_to.username", read_only=True, default=None
    )
    reviewed_by_username = serializers.CharField(
        source="reviewed_by.username", read_only=True, default=None
    )

    class Meta:
        model = Damage
        fields = [
            "id",
            "reported_by",
            "reported_by_username",
            "assigned_to",
            "assigned_to_username",
            "reviewed_by",
            "reviewed_by_username",
            "damage_type",
            "severity",
            "status",
            "image",
            "latitude",
            "longitude",
            "location_name",
            "description",
            "ai_confidence",
            "detection_source",
            "review_notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DamageCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a Damage record (status starts as PENDING)."""

    class Meta:
        model = Damage
        fields = [
            "damage_type",
            "severity",
            "image",
            "latitude",
            "longitude",
            "location_name",
            "description",
            "ai_confidence",
            "detection_source",
        ]

    def validate(self, attrs):
        _validate_gps_pair(attrs)
        return attrs


class DamageInspectorUpdateSerializer(serializers.ModelSerializer):
    """Serializer for Inspectors editing their own PENDING Damage records."""

    class Meta:
        model = Damage
        fields = [
            "damage_type",
            "severity",
            "image",
            "latitude",
            "longitude",
            "location_name",
            "description",
            "ai_confidence",
            "detection_source",
        ]

    def validate(self, attrs):
        _validate_gps_pair(attrs, instance=self.instance)
        return attrs


class DamageAdminUpdateSerializer(serializers.ModelSerializer):
    """Serializer for Admins editing Damage records."""

    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.INSPECTOR),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Damage
        fields = [
            "damage_type",
            "severity",
            "image",
            "latitude",
            "longitude",
            "location_name",
            "description",
            "ai_confidence",
            "detection_source",
            "assigned_to",
            "review_notes",
        ]

    def validate(self, attrs):
        _validate_gps_pair(attrs, instance=self.instance)
        return attrs


class DamageAssignSerializer(serializers.Serializer):
    """Serializer for assigning or unassigning an Inspector to a Damage record."""

    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.INSPECTOR),
        allow_null=True,
        required=True,
    )


class DamageStatusSerializer(serializers.Serializer):
    """Serializer for transitioning a Damage record's status with validation."""

    status = serializers.ChoiceField(choices=Damage.Status.choices, required=True)
    review_notes = serializers.CharField(required=False, allow_blank=True)

    def validate_status(self, new_status):
        damage = self.context["damage"]
        allowed = VALID_STATUS_TRANSITIONS.get(damage.status, set())
        if new_status not in allowed:
            raise serializers.ValidationError(
                f"Cannot transition status from {damage.status} to {new_status}."
            )
        return new_status
