"""API tests for registration, JWT login and the /me endpoint."""

import pytest
from django.urls import reverse
from rest_framework import status

from accounts.models import User
from conftest import TEST_PASSWORD

REGISTER_URL = reverse("accounts:register")
TOKEN_URL = reverse("accounts:token_obtain_pair")
REFRESH_URL = reverse("accounts:token_refresh")
ME_URL = reverse("accounts:me")

STRONG_PASSWORD = "Blue-kettle-2026!"


def register_payload(**overrides):
    data = {
        "username": "newcustomer",
        "email": "New.Customer@Example.com",
        "password": STRONG_PASSWORD,
        "first_name": "Nora",
        "last_name": "Ivanova",
    }
    data.update(overrides)
    return data


pytestmark = pytest.mark.django_db


# --- Acceptance criterion: register -> token -> /me ----------------------


def test_new_customer_can_register_log_in_and_call_me(api_client):
    response = api_client.post(REGISTER_URL, register_payload(), format="json")
    assert response.status_code == status.HTTP_201_CREATED

    response = api_client.post(
        TOKEN_URL,
        {"username": "newcustomer", "password": STRONG_PASSWORD},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert {"access", "refresh"} <= response.data.keys()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    response = api_client.get(ME_URL)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["username"] == "newcustomer"
    assert response.data["role"] == User.Role.CUSTOMER


# --- Registration ---------------------------------------------------------


def test_register_creates_customer_and_hides_password(api_client):
    response = api_client.post(REGISTER_URL, register_payload(), format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert "password" not in response.data
    assert response.data["role"] == User.Role.CUSTOMER
    user = User.objects.get(username="newcustomer")
    assert user.role == User.Role.CUSTOMER
    assert user.email == "new.customer@example.com"  # normalised
    assert user.check_password(STRONG_PASSWORD)  # stored hashed, not plain


def test_register_ignores_role_in_request_body(api_client):
    response = api_client.post(
        REGISTER_URL, register_payload(role=User.Role.MANAGER), format="json"
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert User.objects.get(username="newcustomer").role == User.Role.CUSTOMER


@pytest.mark.parametrize("weak_password", ["short", "password123", "12345678901"])
def test_register_rejects_weak_password(api_client, weak_password):
    response = api_client.post(
        REGISTER_URL, register_payload(password=weak_password), format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "password" in response.data
    assert not User.objects.filter(username="newcustomer").exists()


@pytest.mark.parametrize("missing", ["username", "email", "password"])
def test_register_requires_field(api_client, missing):
    payload = register_payload()
    del payload[missing]

    response = api_client.post(REGISTER_URL, payload, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert missing in response.data


def test_register_rejects_duplicate_username(api_client, customer):
    response = api_client.post(
        REGISTER_URL, register_payload(username=customer.username), format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "username" in response.data


def test_register_rejects_duplicate_email_case_insensitive(api_client, make_user):
    make_user("existing", email="taken@example.com")

    response = api_client.post(
        REGISTER_URL, register_payload(email="TAKEN@example.com"), format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "email" in response.data


def test_register_works_even_with_an_invalid_token_header(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")

    response = api_client.post(REGISTER_URL, register_payload(), format="json")

    assert response.status_code == status.HTTP_201_CREATED


# --- Tokens ---------------------------------------------------------------


def test_token_rejects_wrong_password(api_client, customer):
    response = api_client.post(
        TOKEN_URL,
        {"username": customer.username, "password": "wrong-password"},
        format="json",
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_token_rejects_inactive_user(api_client, customer):
    customer.is_active = False
    customer.save()

    response = api_client.post(
        TOKEN_URL,
        {"username": customer.username, "password": TEST_PASSWORD},
        format="json",
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_refresh_token_returns_new_access_token(api_client, customer):
    tokens = api_client.post(
        TOKEN_URL,
        {"username": customer.username, "password": TEST_PASSWORD},
        format="json",
    ).data

    response = api_client.post(
        REFRESH_URL, {"refresh": tokens["refresh"]}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert "access" in response.data


def test_refresh_rejects_access_token(api_client, customer):
    tokens = api_client.post(
        TOKEN_URL,
        {"username": customer.username, "password": TEST_PASSWORD},
        format="json",
    ).data

    response = api_client.post(
        REFRESH_URL, {"refresh": tokens["access"]}, format="json"
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


# --- /me ----------------------------------------------------------------------


def test_me_requires_authentication(api_client):
    response = api_client.get(ME_URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_me_rejects_invalid_token(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")

    response = api_client.get(ME_URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.parametrize("role", list(User.Role))
def test_me_returns_own_profile_for_every_role(make_user, client_for, role):
    user = make_user(f"user_{role}", role=role, email=f"{role}@example.com")

    response = client_for(user).get(ME_URL)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": "",
        "last_name": "",
        "role": role,
    }


def test_me_patch_updates_name_and_email(client_for, customer):
    response = client_for(customer).patch(
        ME_URL,
        {"first_name": "Ana", "email": "Ana@Example.com"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    customer.refresh_from_db()
    assert customer.first_name == "Ana"
    assert customer.email == "ana@example.com"


def test_me_patch_cannot_change_role_or_username(client_for, customer):
    response = client_for(customer).patch(
        ME_URL,
        {"role": User.Role.MANAGER, "username": "hacker"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    customer.refresh_from_db()
    assert customer.role == User.Role.CUSTOMER
    assert customer.username == "customer_a"


def test_me_patch_rejects_email_used_by_someone_else(client_for, customer, make_user):
    make_user("someone", email="someone@example.com")

    response = client_for(customer).patch(
        ME_URL, {"email": "someone@example.com"}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "email" in response.data


def test_me_does_not_allow_put_or_delete(client_for, customer):
    client = client_for(customer)

    assert client.put(ME_URL, {}, format="json").status_code == 405
    assert client.delete(ME_URL).status_code == 405
