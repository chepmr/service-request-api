"""Who may create and edit service requests.

Visibility (who may *see* a request) is decided by
ServiceRequest.objects.visible_to(user). A request the user cannot see
returns 404 before these checks run, so the API never reveals that it exists.
"""

from rest_framework import permissions


class ServiceRequestPermission(permissions.BasePermission):
    """
    - Read: any signed-in user (the queryset limits what they see).
    - Create: customers only. A request always belongs to a customer.
    - Edit details: a customer while their request is still `new`;
      a manager while the request is open. Technicians never edit
      details; they change status through the workflow actions.
    - Closed requests (completed or cancelled) cannot be edited.
    - Assign: managers only, checked here so other roles get 403 at once.
    - Status changes: the rules depend on the current and target status,
      so workflow.py decides them (400 or 403 with a specific message).
    """

    WORKFLOW_ACTIONS = ("assign", "change_status")

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if view.action == "create":
            self.message = "Only customers can create service requests."
            return user.is_customer
        if view.action == "assign":
            self.message = "Only managers can assign technicians."
            return user.is_manager
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if view.action in self.WORKFLOW_ACTIONS:
            return True  # workflow.py checks these in full

        user = request.user
        if obj.is_closed:
            self.message = "Completed or cancelled requests cannot be edited."
            return False
        if user.is_manager:
            return True
        if user.is_customer and obj.customer_id == user.id:
            self.message = "You can only edit a request while it is new."
            return obj.status == obj.Status.NEW

        self.message = "You cannot edit this request's details."
        return False
