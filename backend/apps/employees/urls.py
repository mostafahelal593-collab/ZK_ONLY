from rest_framework.routers import DefaultRouter

from .views import BranchViewSet, DepartmentViewSet, EmployeeViewSet, PositionViewSet, WorkGroupViewSet

router = DefaultRouter()
router.register("branches", BranchViewSet, basename="branch")
router.register("departments", DepartmentViewSet, basename="department")
router.register("positions", PositionViewSet, basename="position")
router.register("work-groups", WorkGroupViewSet, basename="work-group")
router.register("employees", EmployeeViewSet, basename="employee")
urlpatterns = router.urls
