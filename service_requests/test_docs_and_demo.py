"""Tests for the API documentation and the seed_demo command."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse
from rest_framework import status

from accounts.models import User
from service_requests.management.commands.seed_demo import (
    DEFAULT_PASSWORD,
    DEMO_REQUESTS,
)
from service_requests.models import ServiceRequest

pytestmark = pytest.mark.django_db


# --- API documentation ----------------------------------------------------------


def test_schema_is_valid_and_has_no_warnings(tmp_path):
    # Same check as `manage.py spectacular --validate --fail-on-warn`.
    call_command(
        "spectacular",
        "--validate",
        "--fail-on-warn",
        "--file",
        str(tmp_path / "schema.yml"),
    )


def test_schema_lists_every_endpoint(api_client):
    response = api_client.get(reverse("schema"), {"format": "json"})

    assert response.status_code == status.HTTP_200_OK
    paths = set(response.json()["paths"])
    assert paths == {
        "/api/v1/auth/register/",
        "/api/v1/auth/token/",
        "/api/v1/auth/token/refresh/",
        "/api/v1/auth/me/",
        "/api/v1/requests/",
        "/api/v1/requests/{id}/",
        "/api/v1/requests/{id}/assign/",
        "/api/v1/requests/{id}/status/",
    }


def test_schema_offers_jwt_bearer_login(api_client):
    schema = api_client.get(reverse("schema"), {"format": "json"}).json()

    scheme = schema["components"]["securitySchemes"]["jwtAuth"]
    assert scheme["type"] == "http"
    assert scheme["scheme"] == "bearer"


def test_schema_documents_list_parameters(api_client):
    schema = api_client.get(reverse("schema"), {"format": "json"}).json()

    params = {p["name"] for p in schema["paths"]["/api/v1/requests/"]["get"]["parameters"]}
    assert {"status", "priority", "technician", "search", "ordering", "page"} <= params


def test_registration_is_public_and_requests_need_a_token(api_client):
    schema = api_client.get(reverse("schema"), {"format": "json"}).json()
    paths = schema["paths"]

    # In OpenAPI, an operation with no `security` entry needs no login.
    assert "security" not in paths["/api/v1/auth/register/"]["post"]
    assert {"jwtAuth": []} in paths["/api/v1/requests/"]["get"]["security"]


@pytest.mark.parametrize("url_name", ["swagger-ui", "redoc"])
def test_docs_pages_load_without_logging_in(api_client, url_name):
    response = api_client.get(reverse(url_name))

    assert response.status_code == status.HTTP_200_OK
    assert b"/api/schema/" in response.content


# --- seed_demo --------------------------------------------------------------------


def run_seed(*args):
    out = StringIO()
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def debug_on(settings):
    settings.DEBUG = True


def test_seed_demo_creates_a_user_for_every_role(debug_on):
    run_seed()

    roles = set(User.objects.values_list("role", flat=True))
    assert roles == {User.Role.CUSTOMER, User.Role.TECHNICIAN, User.Role.MANAGER}
    assert User.objects.get(username="demo_manager").check_password(DEFAULT_PASSWORD)


def test_seed_demo_creates_requests_in_every_status(debug_on):
    run_seed()

    assert ServiceRequest.objects.count() == len(DEMO_REQUESTS)
    statuses = set(ServiceRequest.objects.values_list("status", flat=True))
    assert statuses == set(ServiceRequest.Status.values)


def test_seed_demo_data_passes_model_validation(debug_on):
    run_seed()

    for request in ServiceRequest.objects.all():
        request.full_clean()


def test_seed_demo_can_run_twice_without_duplicates(debug_on):
    run_seed()
    run_seed()

    assert User.objects.count() == 5
    assert ServiceRequest.objects.count() == len(DEMO_REQUESTS)


def test_seed_demo_leaves_other_data_alone(debug_on, make_request, customer):
    real_request = make_request(title="A real customer's job")

    run_seed()

    assert ServiceRequest.objects.filter(pk=real_request.pk).exists()
    assert User.objects.filter(pk=customer.pk).exists()


def test_seed_demo_resets_changed_demo_password(debug_on):
    run_seed()
    manager = User.objects.get(username="demo_manager")
    manager.set_password("something-else")
    manager.save()

    run_seed()

    manager.refresh_from_db()
    assert manager.check_password(DEFAULT_PASSWORD)


def test_seed_demo_accepts_a_custom_password(debug_on):
    run_seed("--password", "my-own-demo-pass")

    assert User.objects.get(username="demo_customer").check_password("my-own-demo-pass")


def test_seed_demo_with_admin_creates_superuser(debug_on):
    run_seed("--with-admin")

    admin = User.objects.get(username="demo_admin")
    assert admin.is_superuser and admin.is_staff


def test_seed_demo_without_admin_creates_no_staff(debug_on):
    run_seed()

    assert not User.objects.filter(is_staff=True).exists()


def test_seed_demo_refuses_when_debug_is_off(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="DEBUG off"):
        run_seed()

    assert not User.objects.exists()


def test_seed_demo_force_runs_when_debug_is_off(settings):
    settings.DEBUG = False

    run_seed("--force")

    assert User.objects.filter(username="demo_manager").exists()


def test_demo_users_can_log_in_and_see_data(debug_on, api_client):
    run_seed()

    tokens = api_client.post(
        reverse("accounts:token_obtain_pair"),
        {"username": "demo_technician", "password": DEFAULT_PASSWORD},
        format="json",
    ).data
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    response = api_client.get(reverse("service_requests:request-list"))

    # demo_technician is assigned the lock, the fan and the window jobs.
    assert response.data["count"] == 3


def test_seed_demo_prints_a_summary(debug_on):
    output = run_seed()

    assert "Demo data ready." in output
    assert "demo_manager" in output
    assert "/api/docs/" in output
