from rest_framework.routers import DefaultRouter

from .views import ImportJobViewSet

router = DefaultRouter()
router.register("zk-import/jobs", ImportJobViewSet, basename="zk-import-job")
urlpatterns = router.urls
