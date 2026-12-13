from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Project user. Every account has exactly one role.

    Defined before the first migration: swapping AUTH_USER_MODEL later
    is painful, so a custom model is created up front even if it is small.
    """

    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        TECHNICIAN = "technician", "Technician"
        MANAGER = "manager", "Manager"

    # Default is the least-privileged role: self-registered users
    # must never become technicians or managers by accident.
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
    )

    @property
    def is_customer(self):
        return self.role == self.Role.CUSTOMER

    @property
    def is_technician(self):
        return self.role == self.Role.TECHNICIAN

    @property
    def is_manager(self):
        return self.role == self.Role.MANAGER

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
