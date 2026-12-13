"""Rate-limit tests.

The real limits (see REST_FRAMEWORK in settings) are too high to reach in a
quick test, so these tests lower them. DRF reads the rates once when it is
imported, so they are patched on the throttle class rather than in settings.
"""

import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework import status
from rest_framework.throttling import SimpleRateThrottle

from conftest import TEST_PASSWORD

TOKEN_URL = reverse("accounts:token_obtain_pair")
REGISTER_URL = reverse("accounts:register")
ME_URL = reverse("accounts:me")
REQUESTS_URL = reverse("service_requests:request-list")

pytestmark = pytest.mark.django_db


@pytest.fixture
def low_limits(monkeypatch):
    monkeypatch.setattr(
        SimpleRateThrottle,
        "THROTTLE_RATES",
        {"anon": "3/minute", "user": "3/minute", "auth": "2/minute"},
    )


def test_settings_define_every_rate_the_code_uses():
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert set(rates) == {"anon", "user", "auth"}


def test_login_is_limited(low_limits, api_client, customer):
    credentials = {"username": customer.username, "password": TEST_PASSWORD}

    codes = [
        api_client.post(TOKEN_URL, credentials, format="json").status_code
        for _ in range(3)
    ]

    assert codes == [200, 200, 429]


def test_failed_logins_count_towards_the_limit(low_limits, api_client, customer):
    wrong = {"username": customer.username, "password": "guess"}

    codes = [api_client.post(TOKEN_URL, wrong, format="json").status_code for _ in range(3)]

    assert codes == [401, 401, 429]


def test_limited_response_says_when_to_retry(low_limits, api_client, customer):
    wrong = {"username": customer.username, "password": "guess"}
    for _ in range(2):
        api_client.post(TOKEN_URL, wrong, format="json")

    response = api_client.post(TOKEN_URL, wrong, format="json")

    assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert "Retry-After" in response.headers


def test_registration_is_limited(low_limits, api_client):
    def register(n):
        return api_client.post(
            REGISTER_URL,
            {
                "username": f"user{n}",
                "email": f"user{n}@example.com",
                "password": "Blue-kettle-2026!",
            },
            format="json",
        ).status_code

    assert [register(n) for n in range(3)] == [201, 201, 429]


def test_signed_in_users_are_limited_per_account(low_limits, client_for, customer):
    client = client_for(customer)

    codes = [client.get(REQUESTS_URL).status_code for _ in range(4)]

    assert codes == [200, 200, 200, 429]


def test_one_users_limit_does_not_block_another(
    low_limits, client_for, customer, other_customer
):
    busy = client_for(customer)
    for _ in range(3):
        busy.get(ME_URL)

    assert busy.get(ME_URL).status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert client_for(other_customer).get(ME_URL).status_code == status.HTTP_200_OK


def test_anonymous_clients_are_limited_on_public_endpoints(low_limits, api_client):
    schema_url = reverse("schema")

    codes = [api_client.get(schema_url).status_code for _ in range(4)]

    assert codes == [200, 200, 200, 429]


def test_requests_without_token_are_rejected_before_rate_limiting(
    low_limits, api_client
):
    # DRF checks permissions before rate limits, so a missing token is
    # always a clear 401 and is never counted against the limit.
    codes = [api_client.get(REQUESTS_URL).status_code for _ in range(5)]

    assert codes == [401] * 5
