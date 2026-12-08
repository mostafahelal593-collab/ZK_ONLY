from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("salary-structures", views.SalaryStructureViewSet, basename="salary-structure")
router.register("advances", views.AdvanceViewSet, basename="advance")
router.register("payroll-settings", views.PayrollSettingsViewSet, basename="payroll-settings")

urlpatterns = [
    path("payroll/calculate/", views.calculate),
    path("payroll/items/<int:item_id>/", views.delete_item),
    path("payroll/<int:year>/<int:month>/export/", views.export),
    path("payroll/<int:year>/<int:month>/approve-all/", views.approve_month),
    path("payroll/<int:year>/<int:month>/lock-all/", views.lock_month),
    path("payroll/<int:employee_id>/<int:year>/<int:month>/", views.employee_month),
    path("payroll/<int:year>/<int:month>/", views.month_list),
    path("payroll/<int:pk>/approve/", views.approve),
    path("payroll/<int:pk>/lock/", views.lock),
    path("payroll/<int:pk>/reopen/", views.reopen),
    path("payroll/<int:pk>/items/", views.add_item),
    path("payroll/<int:pk>/payslip/", views.payslip),
    path("payroll/<int:pk>/", views.detail),
    path("", include(router.urls)),
]
