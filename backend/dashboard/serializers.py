from rest_framework import serializers

from damages.models import Damage


class DashboardDamageSummarySerializer(serializers.ModelSerializer):
    """Compact Damage summary for dashboard recent_damages lists."""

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
            "location_name",
            "reported_by_username",
            "assigned_to_username",
            "created_at",
        ]
        read_only_fields = fields
