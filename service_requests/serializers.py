from rest_framework import serializers

from accounts.models import User

from .models import ServiceRequest
from .workflow import SETTABLE_STATUSES


class UserSummarySerializer(serializers.ModelSerializer):
    """Who is on a request. No email or other private details."""

    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name")
        read_only_fields = fields


class ServiceRequestSerializer(serializers.ModelSerializer):
    """Read and edit a request's details.

    Clients may only write the job details: title, description, address and
    priority. The customer comes from the token, and status and technician
    change only through the workflow actions (milestone 4), so they are
    read-only here. Values sent for read-only fields are ignored.
    """

    customer = UserSummarySerializer(read_only=True)
    technician = UserSummarySerializer(read_only=True)

    class Meta:
        model = ServiceRequest
        fields = (
            "id",
            "title",
            "description",
            "address",
            "priority",
            "status",
            "customer",
            "technician",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "customer",
            "technician",
            "created_at",
            "updated_at",
        )


class AssignSerializer(serializers.Serializer):
    """Body of POST /requests/{id}/assign/."""

    technician = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.TECHNICIAN, is_active=True),
        error_messages={
            "does_not_exist": "User {pk_value} is not an active technician.",
        },
    )


class StatusChangeSerializer(serializers.Serializer):
    """Body of POST /requests/{id}/status/."""

    status = serializers.ChoiceField(
        choices=[(s.value, s.label) for s in SETTABLE_STATUSES],
        error_messages={
            "invalid_choice": (
                "'{input}' cannot be set here. Use one of: "
                + ", ".join(s.value for s in SETTABLE_STATUSES)
                + ". Use the assign action to assign a technician."
            ),
        },
    )
