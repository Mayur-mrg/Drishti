from django.urls import path

from .views import (
    DamageInspectionHistoryView,
    InspectionDetailView,
    InspectionListCreateView,
)

urlpatterns = [
    path("", InspectionListCreateView.as_view(), name="inspection_list_create"),
    path("<int:pk>/", InspectionDetailView.as_view(), name="inspection_detail"),
    path(
        "damage/<int:damage_id>/",
        DamageInspectionHistoryView.as_view(),
        name="damage_inspection_history",
    ),
]
