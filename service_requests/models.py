from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import User


class ServiceRequestQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Requests this user may see. One place decides visibility, so the
        list, the detail view and every action stay consistent.

        - customer: only their own requests
        - technician: only requests assigned to them
        - manager: everything
        - anyone else (anonymous, unknown role): nothing
        """
        if not user or not user.is_authenticated:
            return self.none()
        if user.is_manager:
            return self.all()
        if user.is_technician:
            return self.filter(technician=user)
        if user.is_customer:
            return self.filter(customer=user)
        return self.none()

    def with_priority_rank(self):
        """Add `priority_rank` (low=0 ... urgent=3) so lists can sort by
        urgency; sorting the text values would put "high" before "low"."""
        Priority = self.model.Priority
        return self.annotate(
            priority_rank=models.Case(
                models.When(priority=Priority.LOW, then=0),
                models.When(priority=Priority.NORMAL, then=1),
                models.When(priority=Priority.HIGH, then=2),
                models.When(priority=Priority.URGENT, then=3),
                output_field=models.IntegerField(),
            )
        )


class ServiceRequest(models.Model):
    """A job a customer asks the business to do, such as repairing a boiler.

    Which status changes are allowed is enforced by the API (milestone 4).
    clean() checks the rules that must hold for any valid request: the right
    role on each side, and a technician on every assigned job. Django runs
    clean() from forms (including the admin) and full_clean(), not on save().
    """

    class Status(models.TextChoices):
        NEW = "new", "New"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    # Finished requests are read-only for everyone.
    CLOSED_STATUSES = (Status.COMPLETED, Status.CANCELLED)

    # Statuses that only make sense once someone is responsible for the job.
    STATUSES_NEEDING_TECHNICIAN = (
        Status.ASSIGNED,
        Status.IN_PROGRESS,
        Status.COMPLETED,
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=255)
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.NORMAL,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )

    # PROTECT: a customer with job history cannot be deleted by accident;
    # deactivate the account instead (is_active=False).
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="service_requests",
        limit_choices_to={"role": User.Role.CUSTOMER},
    )
    # PROTECT: the business must always know who did a job. When a
    # technician leaves, deactivate the account and reassign open jobs.
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_requests",
        limit_choices_to={"role": User.Role.TECHNICIAN},
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ServiceRequestQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"#{self.pk} {self.title} ({self.get_status_display()})"

    @property
    def is_closed(self):
        return self.status in self.CLOSED_STATUSES

    def clean(self):
        errors = {}

        if self.customer_id and not self.customer.is_customer:
            errors["customer"] = "The customer must be a user with the customer role."

        if self.technician_id and not self.technician.is_technician:
            errors["technician"] = (
                "The technician must be a user with the technician role."
            )
        elif not self.technician_id and self.status in self.STATUSES_NEEDING_TECHNICIAN:
            errors["technician"] = (
                f"A request with status '{self.get_status_display()}' "
                "needs an assigned technician."
            )

        if errors:
            raise ValidationError(errors)
