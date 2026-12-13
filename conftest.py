"""Shared pytest fixtures: one user per role and a factory for requests.

Fixtures here are available to every test file without importing them.
"""

import pytest

from accounts.models import User
from service_requests.models import ServiceRequest

TEST_PASSWORD = "test-pass-12345"


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """Real password hashing is slow on purpose; tests don't need that."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def make_user(db):
    def _make_user(username, role=User.Role.CUSTOMER, **extra):
        return User.objects.create_user(
            username=username, password=TEST_PASSWORD, role=role, **extra
        )

    return _make_user


@pytest.fixture
def customer(make_user):
    return make_user("customer_a", User.Role.CUSTOMER)


@pytest.fixture
def other_customer(make_user):
    return make_user("customer_b", User.Role.CUSTOMER)


@pytest.fixture
def technician(make_user):
    return make_user("tech_a", User.Role.TECHNICIAN)


@pytest.fixture
def other_technician(make_user):
    return make_user("tech_b", User.Role.TECHNICIAN)


@pytest.fixture
def manager(make_user):
    return make_user("manager", User.Role.MANAGER)


@pytest.fixture
def make_request(db, customer):
    """Create a ServiceRequest; the default customer is `customer`."""

    def _make_request(**fields):
        fields.setdefault("title", "Boiler not heating")
        fields.setdefault("address", "1 Main Street")
        fields.setdefault("customer", customer)
        return ServiceRequest.objects.create(**fields)

    return _make_request
