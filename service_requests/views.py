from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import exceptions, filters, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import workflow
from .filters import ServiceRequestFilter, ServiceRequestOrdering
from .models import ServiceRequest
from .permissions import ServiceRequestPermission
from .serializers import (
    AssignSerializer,
    ServiceRequestSerializer,
    StatusChangeSerializer,
)


class ServiceRequestViewSet(viewsets.ModelViewSet):
    """
    /api/v1/requests/                GET list (filter, search, order, paginate),
                                     POST create
    /api/v1/requests/{id}/           GET detail, PATCH / PUT edit details
    /api/v1/requests/{id}/assign/    POST {"technician": id}   (manager)
    /api/v1/requests/{id}/status/    POST {"status": "..."}     (see workflow.py)

    There is no DELETE: requests are cancelled, not deleted, so the
    business keeps a full history.
    """

    serializer_class = ServiceRequestSerializer
    permission_classes = [ServiceRequestPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    # Listing: ?status=new&priority=high, ?search=boiler, ?ordering=-priority,
    # ?page=2&page_size=50. See filters.py for every parameter.
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, ServiceRequestOrdering]
    filterset_class = ServiceRequestFilter
    search_fields = ["title", "description", "address"]
    ordering = ["-created_at"]

    def get_queryset(self):
        # visible_to() limits rows by role; filters can only narrow further.
        # select_related loads customer and technician in the same query.
        return (
            ServiceRequest.objects.visible_to(self.request.user)
            .with_priority_rank()
            .select_related("customer", "technician")
        )

    def perform_create(self, serializer):
        # The owner always comes from the token, never from the request body.
        serializer.save(customer=self.request.user)

    @action(detail=True, methods=["post"], serializer_class=AssignSerializer)
    def assign(self, request, pk=None):
        service_request = self.get_object()  # 404 if not visible
        body = self.get_serializer(data=request.data)
        body.is_valid(raise_exception=True)

        return self._run_workflow(
            service_request,
            workflow.assign,
            technician=body.validated_data["technician"],
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="status",
        serializer_class=StatusChangeSerializer,
    )
    def change_status(self, request, pk=None):
        service_request = self.get_object()  # 404 if not visible
        body = self.get_serializer(data=request.data)
        body.is_valid(raise_exception=True)

        return self._run_workflow(
            service_request,
            workflow.change_status,
            new_status=body.validated_data["status"],
        )

    def _run_workflow(self, service_request, step, **kwargs):
        """Run a workflow step on a locked row; map its errors to HTTP."""
        try:
            with transaction.atomic():
                current = workflow.locked(service_request)
                updated = step(current, user=self.request.user, **kwargs)
        except workflow.NotAllowed as exc:
            raise exceptions.PermissionDenied(str(exc))
        except workflow.WorkflowError as exc:
            raise exceptions.ValidationError({"status": [str(exc)]})

        # Re-read with related users so the response shows the new state.
        updated = ServiceRequest.objects.select_related(
            "customer", "technician"
        ).get(pk=updated.pk)
        return Response(ServiceRequestSerializer(updated).data)
