from django.urls import path

from .views import (
    DamageAssignView,
    DamageDetailView,
    DamageListCreateView,
    DamageStatusUpdateView,
)

urlpatterns = [
    path("", DamageListCreateView.as_view(), name="damage_list_create"),
    path("<int:pk>/", DamageDetailView.as_view(), name="damage_detail"),
    path("<int:pk>/assign/", DamageAssignView.as_view(), name="damage_assign"),
    path("<int:pk>/status/", DamageStatusUpdateView.as_view(), name="damage_status"),
]
