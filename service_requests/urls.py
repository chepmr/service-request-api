from rest_framework.routers import SimpleRouter

from .views import ServiceRequestViewSet

app_name = "service_requests"

router = SimpleRouter()
router.register("requests", ServiceRequestViewSet, basename="request")

urlpatterns = router.urls
