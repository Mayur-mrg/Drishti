from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole

from .models import Damage
from .permissions import CanAccessDamage
from .serializers import (
    DamageAdminUpdateSerializer,
    DamageAssignSerializer,
    DamageCreateSerializer,
    DamageInspectorUpdateSerializer,
    DamageSerializer,
    DamageStatusSerializer,
)


class DamageListCreateView(generics.ListCreateAPIView):
    """
    GET: Admin lists all damages; Inspector lists own or assigned damages.
    POST: Authenticated Admin or Inspector creates a new PENDING damage record.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Damage.objects.select_related(
            "reported_by", "assigned_to", "reviewed_by"
        )
        if user.role != "ADMIN":
            qs = qs.filter(Q(reported_by=user) | Q(assigned_to=user))

        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        type_filter = self.request.query_params.get("damage_type")
        if type_filter:
            qs = qs.filter(damage_type=type_filter)

        severity_filter = self.request.query_params.get("severity")
        if severity_filter:
            qs = qs.filter(severity=severity_filter)

        return qs

    def get_serializer_class(self):
        if self.request.method == "POST":
            return DamageCreateSerializer
        return DamageSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        damage = serializer.save(
            reported_by=request.user,
            status=Damage.Status.PENDING,
        )
        return Response(
            DamageSerializer(damage).data,
            status=status.HTTP_201_CREATED,
        )


class DamageDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET: Admin or owning/assigned Inspector retrieves a damage record.
    PATCH/PUT: Admin edits any record; Inspector edits own PENDING record only.
    DELETE: Admin only.
    """

    queryset = Damage.objects.select_related(
        "reported_by", "assigned_to", "reviewed_by"
    )
    permission_classes = [permissions.IsAuthenticated, CanAccessDamage]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            if self.request.user.role == "ADMIN":
                return DamageAdminUpdateSerializer
            return DamageInspectorUpdateSerializer
        return DamageSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        damage = serializer.save()
        return Response(DamageSerializer(damage).data, status=status.HTTP_200_OK)


class DamageAssignView(APIView):
    """Admin-only endpoint to assign or unassign an Inspector to a damage record."""

    permission_classes = [permissions.IsAuthenticated, IsAdminRole]

    def patch(self, request, pk):
        damage = get_object_or_404(Damage, pk=pk)
        serializer = DamageAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        damage.assigned_to = serializer.validated_data["assigned_to"]
        damage.save(update_fields=["assigned_to", "updated_at"])
        return Response(DamageSerializer(damage).data, status=status.HTTP_200_OK)


class DamageStatusUpdateView(APIView):
    """Admin-only endpoint to transition a damage record's status."""

    permission_classes = [permissions.IsAuthenticated, IsAdminRole]

    def patch(self, request, pk):
        damage = get_object_or_404(Damage, pk=pk)
        serializer = DamageStatusSerializer(
            data=request.data,
            context={"damage": damage},
        )
        serializer.is_valid(raise_exception=True)
        damage.status = serializer.validated_data["status"]
        damage.reviewed_by = request.user
        update_fields = ["status", "reviewed_by", "updated_at"]
        if "review_notes" in serializer.validated_data:
            damage.review_notes = serializer.validated_data["review_notes"]
            update_fields.append("review_notes")
        damage.save(update_fields=update_fields)
        return Response(DamageSerializer(damage).data, status=status.HTTP_200_OK)
