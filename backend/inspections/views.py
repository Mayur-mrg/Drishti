from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from damages.models import Damage

from .models import Inspection
from .permissions import CanAccessInspection
from .serializers import (
    InspectionAdminCreateSerializer,
    InspectionAdminUpdateSerializer,
    InspectionInspectorCreateSerializer,
    InspectionInspectorUpdateSerializer,
    InspectionSerializer,
)


class InspectionListCreateView(generics.ListCreateAPIView):
    """
    GET: Admin lists all inspections; Inspector lists own or accessible-damage inspections.
    POST: Admin creates/assigns an inspection; Inspector creates for own/assigned damage.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Inspection.objects.select_related("damage", "inspector", "assigned_by")
        if user.role != "ADMIN":
            qs = qs.filter(
                Q(inspector=user)
                | Q(damage__reported_by=user)
                | Q(damage__assigned_to=user)
            ).distinct()

        damage_id = self.request.query_params.get("damage")
        if damage_id:
            qs = qs.filter(damage_id=damage_id)

        inspector_id = self.request.query_params.get("inspector")
        if inspector_id:
            qs = qs.filter(inspector_id=inspector_id)

        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        return qs

    def get_serializer_class(self):
        if self.request.method == "POST":
            if self.request.user.role == "ADMIN":
                return InspectionAdminCreateSerializer
            return InspectionInspectorCreateSerializer
        return InspectionSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if request.user.role == "ADMIN":
            inspection = serializer.save(
                assigned_by=request.user,
                status=Inspection.Status.SCHEDULED,
            )
        else:
            inspection = serializer.save(
                inspector=request.user,
                assigned_by=None,
                status=Inspection.Status.SCHEDULED,
            )
        return Response(
            InspectionSerializer(inspection).data,
            status=status.HTTP_201_CREATED,
        )


class InspectionDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET: Admin or involved Inspector retrieves inspection.
    PATCH/PUT: Admin updates any inspection; Inspector updates own SCHEDULED/IN_PROGRESS only.
    DELETE: Admin only.
    """

    queryset = Inspection.objects.select_related("damage", "inspector", "assigned_by")
    permission_classes = [permissions.IsAuthenticated, CanAccessInspection]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            if self.request.user.role == "ADMIN":
                return InspectionAdminUpdateSerializer
            return InspectionInspectorUpdateSerializer
        return InspectionSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        inspection = serializer.save()
        return Response(InspectionSerializer(inspection).data, status=status.HTTP_200_OK)


class DamageInspectionHistoryView(generics.ListAPIView):
    """Chronological inspection history for a specific Damage record."""

    serializer_class = InspectionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        damage = get_object_or_404(Damage, pk=self.kwargs["damage_id"])
        user = self.request.user
        qs = Inspection.objects.select_related(
            "damage", "inspector", "assigned_by"
        ).filter(damage=damage)

        if user.role != "ADMIN":
            has_damage_access = (
                damage.reported_by_id == user.id or damage.assigned_to_id == user.id
            )
            if not has_damage_access and not qs.filter(inspector=user).exists():
                raise PermissionDenied(
                    "You do not have permission to view inspection history for this damage."
                )

        return qs
