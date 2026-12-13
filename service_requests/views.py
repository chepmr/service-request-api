from rest_framework import viewsets

from .models import ServiceRequest
from .permissions import ServiceRequestPermission
from .serializers import ServiceRequestSerializer


class ServiceRequestViewSet(viewsets.ModelViewSet):
    """
    /api/v1/requests/        GET list, POST create
    /api/v1/requests/{id}/   GET detail, PATCH / PUT edit details

    There is no DELETE: requests are cancelled, not deleted, so the
    business keeps a full history (cancelling arrives in milestone 4).
    """

    serializer_class = ServiceRequestSerializer
    permission_classes = [ServiceRequestPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        # Load customer and technician in the same query (no N+1 on lists).
        return ServiceRequest.objects.visible_to(self.request.user).select_related(
            "customer", "technician"
        )

    def perform_create(self, serializer):
        # The owner always comes from the token, never from the request body.
        serializer.save(customer=self.request.user)
