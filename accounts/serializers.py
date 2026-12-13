from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """The signed-in user's profile, as returned by /me.

    Users may edit their name and email. `role` and `username` are
    read-only: nobody can promote themselves through the API.
    """

    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name", "role")
        read_only_fields = ("id", "username", "role")

    def validate_email(self, value):
        return validate_unique_email(value, exclude_user=self.instance)


class RegisterSerializer(serializers.ModelSerializer):
    """Customer self-registration.

    The role cannot be chosen: every self-registered account is a
    customer. Technicians and managers are created by staff in the admin.
    """

    email = serializers.EmailField(required=True)
    password = serializers.CharField(
        write_only=True, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "password",
            "first_name",
            "last_name",
            "role",
        )
        # role is read-only: shown in the response, ignored in the request.
        read_only_fields = ("id", "role")

    def validate_email(self, value):
        return validate_unique_email(value)

    def validate(self, attrs):
        # Run Django's password validators (length, common passwords,
        # similarity to the username, all-numeric) on an unsaved user.
        user = User(
            username=attrs.get("username"),
            email=attrs.get("email"),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            password_validation.validate_password(attrs["password"], user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    def create(self, validated_data):
        # create_user hashes the password; never store it as plain text.
        return User.objects.create_user(role=User.Role.CUSTOMER, **validated_data)


def validate_unique_email(value, exclude_user=None):
    """Emails are compared case-insensitively and stored lower-case."""
    value = value.strip().lower()
    users = User.objects.filter(email__iexact=value)
    if exclude_user is not None:
        users = users.exclude(pk=exclude_user.pk)
    if users.exists():
        raise serializers.ValidationError("A user with this email already exists.")
    return value
