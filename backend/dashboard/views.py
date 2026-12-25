from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from damages.models import Damage

from .serializers import DashboardDamageSummarySerializer

User = get_user_model()


def _grouped_counts(queryset, field_name, choices):
    """Return a zero-initialized dict of counts for every choice on field_name."""
    counts = {value: 0 for value, _ in choices}
    rows = queryset.values(field_name).annotate(total=Count("id", distinct=True))
    for row in rows:
        counts[row[field_name]] = row["total"]
    return counts


class DashboardStatsView(APIView):
    """Authenticated, role-aware dashboard statistics endpoint."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role == User.Role.ADMIN:
            return Response(self._admin_stats(), status=status.HTTP_200_OK)
        if user.role == User.Role.INSPECTOR:
            return Response(self._inspector_stats(user), status=status.HTTP_200_OK)
        return Response(
            {"detail": "Unsupported user role."},
            status=status.HTTP_403_FORBIDDEN,
        )

    def _admin_stats(self):
        damages = Damage.objects.all()
        inspector_agg = User.objects.filter(role=User.Role.INSPECTOR).aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(is_active=True)),
            inactive=Count("id", filter=Q(is_active=False)),
        )
        recent = damages.select_related("reported_by", "assigned_to")[:5]

        return {
            "role": User.Role.ADMIN,
            "total_damages": damages.count(),
            "unassigned_damages": damages.filter(assigned_to__isnull=True).count(),
            "by_status": _grouped_counts(damages, "status", Damage.Status.choices),
            "by_severity": _grouped_counts(
                damages, "severity", Damage.Severity.choices
            ),
            "by_damage_type": _grouped_counts(
                damages, "damage_type", Damage.DamageType.choices
            ),
            "by_detection_source": _grouped_counts(
                damages, "detection_source", Damage.DetectionSource.choices
            ),
            "inspectors": {
                "total": inspector_agg["total"] or 0,
                "active": inspector_agg["active"] or 0,
                "inactive": inspector_agg["inactive"] or 0,
            },
            "recent_damages": DashboardDamageSummarySerializer(recent, many=True).data,
        }

    def _inspector_stats(self, user):
        accessible = Damage.objects.filter(Q(reported_by=user) | Q(assigned_to=user))
        recent = accessible.select_related("reported_by", "assigned_to")[:5]

        return {
            "role": User.Role.INSPECTOR,
            "total_damages": accessible.count(),
            "reported_count": accessible.filter(reported_by=user).count(),
            "assigned_count": accessible.filter(assigned_to=user).count(),
            "pending_editable_count": accessible.filter(
                reported_by=user, status=Damage.Status.PENDING
            ).count(),
            "by_status": _grouped_counts(accessible, "status", Damage.Status.choices),
            "by_severity": _grouped_counts(
                accessible, "severity", Damage.Severity.choices
            ),
            "by_damage_type": _grouped_counts(
                accessible, "damage_type", Damage.DamageType.choices
            ),
            "recent_damages": DashboardDamageSummarySerializer(recent, many=True).data,
        }
