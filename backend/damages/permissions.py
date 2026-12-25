from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Damage


class CanAccessDamage(BasePermission):
    """
    Role-based object permission for Damage records:
    - ADMIN: full read, update, and delete access.
    - INSPECTOR: read own or assigned records; edit own records only while PENDING; never delete.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == "ADMIN":
            return True

        if user.role == "INSPECTOR":
            if request.method in SAFE_METHODS:
                return obj.reported_by_id == user.id or obj.assigned_to_id == user.id
            if request.method in ("PUT", "PATCH"):
                return (
                    obj.reported_by_id == user.id
                    and obj.status == Damage.Status.PENDING
                )
            return False

        return False
