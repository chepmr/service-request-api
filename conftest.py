"""Shared pytest fixtures: one user per role and a factory for requests.

Fixtures here are available to every test file without importing them.
"""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from service_requests.models import ServiceRequest

TEST_PASSWORD = "test-pass-12345"


@pytest.fixture(autouse=True)
def clear_rate_limit_counters():
    """Rate-limit counters live in the cache; start every test at zero so
    tests never see each other's requests."""
    cache.clear()
    yield
    cache.clear()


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
def api_client():
    """An anonymous API client (no token)."""
    return APIClient()


@pytest.fixture
def client_for():
    """Return an API client that sends a real JWT access token for `user`.

    Using a real token (rather than force_authenticate) means the tests
    exercise the same authentication path a mobile app would.
    """

    def _client_for(user):
        client = APIClient()
        token = RefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    return _client_for


@pytest.fixture
def make_request(db, customer):
    """Create a ServiceRequest; the default customer is `customer`."""

    def _make_request(**fields):
        fields.setdefault("title", "Boiler not heating")
        fields.setdefault("address", "1 Main Street")
        fields.setdefault("customer", customer)
        return ServiceRequest.objects.create(**fields)

    return _make_request
