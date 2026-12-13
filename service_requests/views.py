from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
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


NOT_FOUND = OpenApiResponse(
    description="Not found, or not visible to you (the API does not reveal "
    "requests that belong to someone else)."
)
FORBIDDEN = OpenApiResponse(description="Your role may not do this.")


@extend_schema_view(
    list=extend_schema(
        summary="List requests",
        description=(
            "What you see depends on your role: customers see their own "
            "requests, technicians the ones assigned to them, managers all of "
            "them. Filters and search only narrow that set.\n\n"
            "`priority` ordering sorts by urgency (low < normal < high < urgent). "
            "Results are paginated: 20 per page, `page_size` up to 100."
        ),
    ),
    create=extend_schema(
        summary="Create a request (customers)",
        description=(
            "The request starts as `new` with no technician. The customer is "
            "taken from your token; `status`, `technician` and `customer` in "
            "the body are ignored."
        ),
        examples=[
            OpenApiExample(
                "Boiler repair",
                value={
                    "title": "Boiler not heating",
                    "description": "No hot water since Monday morning.",
                    "address": "5 Oak Road, Sofia",
                    "priority": "high",
                },
                request_only=True,
            )
        ],
        responses={
            201: ServiceRequestSerializer,
            400: OpenApiResponse(description="Missing or invalid fields."),
            403: OpenApiResponse(description="Only customers can create requests."),
        },
    ),
    retrieve=extend_schema(
        summary="Get one request", responses={200: ServiceRequestSerializer, 404: NOT_FOUND}
    ),
    update=extend_schema(
        summary="Replace a request's details",
        description="Customers: own request while `new`. Managers: any open request.",
        responses={200: ServiceRequestSerializer, 403: FORBIDDEN, 404: NOT_FOUND},
    ),
    partial_update=extend_schema(
        summary="Edit a request's details",
        description=(
            "Only title, description, address and priority can be changed. "
            "Customers: own request while `new`. Managers: any open request. "
            "Completed and cancelled requests cannot be edited."
        ),
        responses={200: ServiceRequestSerializer, 403: FORBIDDEN, 404: NOT_FOUND},
    ),
)
@extend_schema(tags=["requests"])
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

    @extend_schema(
        summary="Assign a technician (managers)",
        description=(
            "Assigns or reassigns an active technician while the request is "
            "`new` or `assigned`. The status becomes `assigned`."
        ),
        examples=[
            OpenApiExample("Assign technician 2", value={"technician": 2}, request_only=True)
        ],
        responses={
            200: ServiceRequestSerializer,
            400: OpenApiResponse(
                description="Not an active technician, or work has already started."
            ),
            403: OpenApiResponse(description="Only managers can assign technicians."),
            404: NOT_FOUND,
        },
    )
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

    @extend_schema(
        summary="Change the status",
        description=(
            "| Move | Who |\n"
            "|---|---|\n"
            "| assigned → in_progress | the assigned technician |\n"
            "| in_progress → completed | the assigned technician |\n"
            "| new or assigned → cancelled | the customer or a manager |\n"
            "| in_progress → cancelled | a manager |\n\n"
            "A move that is not in this table returns **400**. A move your role "
            "may not make returns **403**. Use `assign` to assign a technician."
        ),
        examples=[
            OpenApiExample("Start work", value={"status": "in_progress"}, request_only=True),
            OpenApiExample("Complete", value={"status": "completed"}, request_only=True),
            OpenApiExample("Cancel", value={"status": "cancelled"}, request_only=True),
        ],
        responses={
            200: ServiceRequestSerializer,
            400: OpenApiResponse(description="This move does not exist in the workflow."),
            403: OpenApiResponse(description="Your role may not make this move."),
            404: NOT_FOUND,
        },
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
