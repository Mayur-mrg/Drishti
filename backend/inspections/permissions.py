from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Inspection


class CanAccessInspection(BasePermission):
    """
    Role-based object permission for Inspection records:
    - ADMIN: full read, update, and delete access.
    - INSPECTOR: read own inspections or inspections for accessible damages;
      update own SCHEDULED/IN_PROGRESS inspections only; never delete.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == "ADMIN":
            return True

        if user.role == "INSPECTOR":
            if request.method in SAFE_METHODS:
                return (
                    obj.inspector_id == user.id
                    or obj.damage.reported_by_id == user.id
                    or obj.damage.assigned_to_id == user.id
                )
            if request.method in ("PUT", "PATCH"):
                return obj.inspector_id == user.id and obj.status in (
                    Inspection.Status.SCHEDULED,
                    Inspection.Status.IN_PROGRESS,
                )
            return False

        return False
