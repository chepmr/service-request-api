"""Query parameters for the request list.

Filters run on the role-limited queryset from visible_to(), so they can
only narrow what a user is already allowed to see. A customer who filters
by another customer's id simply gets an empty list.
"""

import django_filters
from rest_framework.filters import OrderingFilter

from .models import ServiceRequest


class ServiceRequestFilter(django_filters.FilterSet):
    """
    ?status=new&status=assigned    one or more statuses
    ?priority=high&priority=urgent one or more priorities
    ?technician=7                  assigned to technician 7
    ?customer=3                    belonging to customer 3
    ?unassigned=true               no technician yet
    ?created_after=2026-12-01      created on or after a date
    ?created_before=2026-12-31     created on or before a date
    """

    status = django_filters.MultipleChoiceFilter(
        choices=ServiceRequest.Status.choices
    )
    priority = django_filters.MultipleChoiceFilter(
        choices=ServiceRequest.Priority.choices
    )
    technician = django_filters.NumberFilter(field_name="technician_id")
    customer = django_filters.NumberFilter(field_name="customer_id")
    unassigned = django_filters.BooleanFilter(
        field_name="technician", lookup_expr="isnull"
    )
    created_after = django_filters.DateFilter(
        field_name="created_at", lookup_expr="date__gte"
    )
    created_before = django_filters.DateFilter(
        field_name="created_at", lookup_expr="date__lte"
    )

    class Meta:
        model = ServiceRequest
        fields = []  # all filters are declared above


class ServiceRequestOrdering(OrderingFilter):
    """?ordering=-created_at, ?ordering=-priority,created_at, ...

    Two additions to DRF's OrderingFilter:

    - `priority` sorts by urgency (low < normal < high < urgent), not
      alphabetically, using the `priority_rank` annotation.
    - `-id` is always added last as a tie-breaker. Without it, rows with
      equal values can swap places between pages, so a client could see
      a request twice or miss one while paging.
    """

    ordering_fields = ("created_at", "updated_at", "priority", "status", "title")
    ordering_param = "ordering"
    ordering_description = (
        "Comma-separated fields; prefix with - for descending. Allowed: "
        "created_at, updated_at, priority (by urgency), status, title. "
        "Default: -created_at. Example: -priority,created_at"
    )

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view) or []
        mapped = [self._database_term(term) for term in ordering]
        if not any(term.lstrip("-") == "id" for term in mapped):
            mapped.append("-id")
        return mapped

    @staticmethod
    def _database_term(term):
        """Translate a public ordering term into what the database sorts by."""
        descending = term.startswith("-")
        name = term.lstrip("-")
        if name == "priority":
            name = "priority_rank"
        return f"-{name}" if descending else name
