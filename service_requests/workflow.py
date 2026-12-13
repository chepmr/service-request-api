"""The request workflow: who may move a request to which status.

    new ──(manager assigns)──> assigned ──(technician)──> in_progress ──(technician)──> completed
     │                            │                           │
     └──(customer or manager)─────┴──────(manager only)───────┴──> cancelled

All rules live here, apart from the views, so they are easy to read, test
and change. Checks run in this order, and the view turns the two
exceptions into HTTP responses:

1. WorkflowError -> 400: the move is not in the diagram at all
   (for example new -> completed, or anything out of completed).
2. NotAllowed    -> 403: the move exists, but this user may not make it
   (for example a customer cancelling once work has started).
"""

from django.db import transaction

from accounts.models import User

from .models import ServiceRequest

Role = User.Role
Status = ServiceRequest.Status


class WorkflowError(Exception):
    """The requested change is not valid from the current status."""


class NotAllowed(Exception):
    """This user may not make this change."""


# Statuses a manager may (re)assign from. Once work has started, the
# assigned technician owns the job until it is completed or cancelled.
ASSIGNABLE_FROM = {Status.NEW, Status.ASSIGNED}

# Every move the `status` action can make, and which roles may make it.
TRANSITIONS = {
    (Status.ASSIGNED, Status.IN_PROGRESS): {Role.TECHNICIAN},
    (Status.IN_PROGRESS, Status.COMPLETED): {Role.TECHNICIAN},
    (Status.NEW, Status.CANCELLED): {Role.CUSTOMER, Role.MANAGER},
    (Status.ASSIGNED, Status.CANCELLED): {Role.CUSTOMER, Role.MANAGER},
    (Status.IN_PROGRESS, Status.CANCELLED): {Role.MANAGER},
}

# What the `status` action accepts. `assigned` is set only by `assign`;
# nothing ever returns a request to `new`.
SETTABLE_STATUSES = tuple(dict.fromkeys(target for _, target in TRANSITIONS))


def assign(service_request, technician, user):
    """Assign (or reassign) a technician. Managers only."""
    if not user.is_manager:
        raise NotAllowed("Only managers can assign technicians.")
    if service_request.status not in ASSIGNABLE_FROM:
        raise WorkflowError(
            f"A request that is '{service_request.get_status_display()}' "
            "cannot be assigned."
        )

    service_request.technician = technician
    service_request.status = Status.ASSIGNED
    service_request.save(update_fields=["technician", "status", "updated_at"])
    return service_request


def change_status(service_request, new_status, user):
    """Move a request to `new_status` if the move exists and this user may make it."""
    current = Status(service_request.status)
    new_status = Status(new_status)

    allowed_roles = TRANSITIONS.get((current, new_status))
    if allowed_roles is None:
        raise WorkflowError(
            f"Cannot change status from '{current.label}' to '{new_status.label}'."
        )

    if user.role not in allowed_roles:
        raise NotAllowed(
            f"A {user.get_role_display().lower()} cannot change the status "
            f"from '{current.label}' to '{new_status.label}'."
        )

    # The view only shows users requests they may see, so these two should
    # never trigger through the API. They keep the rules correct if this
    # function is reused elsewhere (a management command, an admin action).
    if user.is_technician and service_request.technician_id != user.id:
        raise NotAllowed("Only the assigned technician can update this request.")
    if user.is_customer and service_request.customer_id != user.id:
        raise NotAllowed("Customers can only cancel their own requests.")

    service_request.status = new_status
    service_request.save(update_fields=["status", "updated_at"])
    return service_request


def locked(service_request):
    """Re-read the request and lock its row until the transaction ends.

    Two people pressing a button at the same moment (for example, the
    customer cancels while the technician starts work) then happen one
    after the other, and the second sees the first one's result.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("locked() must be called inside transaction.atomic()")
    return ServiceRequest.objects.select_for_update().get(pk=service_request.pk)
