
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import User
from .serializers import (
    DrishtiTokenSerializer,
    InspectorCreateSerializer,
    InspectorSerializer,
    InspectorStatusSerializer,
    UserSerializer,
)
from .permissions import IsAdminRole


class LoginView(TokenObtainPairView):
    serializer_class = DrishtiTokenSerializer


class CurrentUserView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)


class InspectorListCreateView(generics.ListCreateAPIView):
    """Admin-only endpoint to list all Inspectors or create a new Inspector."""

    queryset = User.objects.filter(role=User.Role.INSPECTOR).order_by("id")
    permission_classes = [permissions.IsAuthenticated, IsAdminRole]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return InspectorCreateSerializer
        return InspectorSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inspector = serializer.save()
        return Response(
            InspectorSerializer(inspector).data,
            status=status.HTTP_201_CREATED,
        )


class InspectorStatusUpdateView(APIView):
    """Admin-only endpoint to activate or deactivate an Inspector account."""

    permission_classes = [permissions.IsAuthenticated, IsAdminRole]

    def patch(self, request, pk):
        inspector = get_object_or_404(User, pk=pk, role=User.Role.INSPECTOR)
        serializer = InspectorStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inspector.is_active = serializer.validated_data["is_active"]
        inspector.save(update_fields=["is_active"])
        return Response(
            InspectorSerializer(inspector).data,
            status=status.HTTP_200_OK,
        )
