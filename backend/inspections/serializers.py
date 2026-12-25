from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Inspection

User = get_user_model()

ADMIN_STATUS_TRANSITIONS = {
    Inspection.Status.SCHEDULED: {
        Inspection.Status.IN_PROGRESS,
        Inspection.Status.COMPLETED,
        Inspection.Status.CANCELLED,
    },
    Inspection.Status.IN_PROGRESS: {
        Inspection.Status.COMPLETED,
        Inspection.Status.CANCELLED,
    },
    Inspection.Status.COMPLETED: set(),
    Inspection.Status.CANCELLED: set(),
}

INSPECTOR_STATUS_TRANSITIONS = {
    Inspection.Status.SCHEDULED: {
        Inspection.Status.IN_PROGRESS,
        Inspection.Status.COMPLETED,
    },
    Inspection.Status.IN_PROGRESS: {
        Inspection.Status.COMPLETED,
    },
    Inspection.Status.COMPLETED: set(),
    Inspection.Status.CANCELLED: set(),
}


class InspectionSerializer(serializers.ModelSerializer):
    """Read serializer for Inspection records."""

    inspector_username = serializers.CharField(
        source="inspector.username", read_only=True
    )
    assigned_by_username = serializers.CharField(
        source="assigned_by.username", read_only=True, default=None
    )

    class Meta:
        model = Inspection
        fields = [
            "id",
            "damage",
            "inspector",
            "inspector_username",
            "assigned_by",
            "assigned_by_username",
            "status",
            "scheduled_date",
            "inspected_at",
            "findings",
            "recommended_action",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class InspectionAdminCreateSerializer(serializers.ModelSerializer):
    """Serializer for Admins scheduling/creating an Inspection."""

    inspector = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.INSPECTOR),
        required=True,
    )

    class Meta:
        model = Inspection
        fields = [
            "damage",
            "inspector",
            "scheduled_date",
            "findings",
            "recommended_action",
        ]


class InspectionInspectorCreateSerializer(serializers.ModelSerializer):
    """Serializer for Inspectors creating an Inspection for an accessible Damage."""

    class Meta:
        model = Inspection
        fields = [
            "damage",
            "scheduled_date",
            "findings",
            "recommended_action",
        ]

    def validate_damage(self, damage):
        user = self.context["request"].user
        if damage.reported_by_id != user.id and damage.assigned_to_id != user.id:
            raise serializers.ValidationError(
                "You can only create inspections for damages you reported or are assigned to."
            )
        return damage


class InspectionAdminUpdateSerializer(serializers.ModelSerializer):
    """Serializer for Admins updating an Inspection."""

    inspector = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.INSPECTOR),
        required=False,
    )
    status = serializers.ChoiceField(
        choices=Inspection.Status.choices,
        required=False,
    )

    class Meta:
        model = Inspection
        fields = [
            "inspector",
            "status",
            "scheduled_date",
            "findings",
            "recommended_action",
        ]

    def validate_status(self, new_status):
        current = self.instance.status
        if new_status != current and new_status not in ADMIN_STATUS_TRANSITIONS.get(
            current, set()
        ):
            raise serializers.ValidationError(
                f"Cannot transition inspection status from {current} to {new_status}."
            )
        return new_status


class InspectionInspectorUpdateSerializer(serializers.ModelSerializer):
    """Serializer for Inspectors updating their own SCHEDULED/IN_PROGRESS Inspection."""

    status = serializers.ChoiceField(
        choices=Inspection.Status.choices,
        required=False,
    )

    class Meta:
        model = Inspection
        fields = [
            "status",
            "findings",
            "recommended_action",
        ]

    def validate_status(self, new_status):
        current = self.instance.status
        if new_status != current and new_status not in INSPECTOR_STATUS_TRANSITIONS.get(
            current, set()
        ):
            raise serializers.ValidationError(
                f"Inspectors cannot transition inspection status from {current} to {new_status}."
            )
        return new_status
