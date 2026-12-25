from rest_framework import serializers

from damages.models import Damage
from inspections.models import Inspection


class ReportDamageSerializer(serializers.ModelSerializer):
    reported_by_username = serializers.CharField(
        source="reported_by.username", read_only=True
    )
    assigned_to_username = serializers.CharField(
        source="assigned_to.username", read_only=True, default=None
    )

    class Meta:
        model = Damage
        fields = [
            "id",
            "damage_type",
            "severity",
            "status",
            "detection_source",
            "ai_confidence",
            "location_name",
            "reported_by_username",
            "assigned_to_username",
            "created_at",
        ]
        read_only_fields = fields


class ReportInspectionSerializer(serializers.ModelSerializer):
    inspector_username = serializers.CharField(
        source="inspector.username", read_only=True
    )
    damage_location = serializers.CharField(
        source="damage.location_name", read_only=True
    )

    class Meta:
        model = Inspection
        fields = [
            "id",
            "damage_id",
            "damage_location",
            "inspector_username",
            "status",
            "scheduled_date",
            "inspected_at",
            "findings",
            "recommended_action",
            "created_at",
        ]
        read_only_fields = fields
