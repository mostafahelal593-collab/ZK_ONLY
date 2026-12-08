from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("deduction-policies", views.DeductionPolicyViewSet, basename="deduction-policy")
router.register("deduction-results", views.DeductionResultViewSet, basename="deduction-result")

urlpatterns = [path("", include(router.urls))]
