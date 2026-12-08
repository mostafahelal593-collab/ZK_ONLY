from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("permission-requests", views.PermissionRequestViewSet, basename="permission-request")
router.register("permission-balances", views.BalanceViewSet, basename="permission-balance")
router.register("permission-settings", views.PermissionSettingsViewSet, basename="permission-settings")
router.register("approval-settings", views.ApprovalSettingsViewSet, basename="approval-settings")
router.register("notifications", views.NotificationViewSet, basename="in-app-notification")

urlpatterns = [path("", include(router.urls))]
