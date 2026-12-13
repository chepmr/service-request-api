"""API tests for /api/v1/requests/: visibility per role and edit permissions."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from rest_framework import status

from service_requests.models import ServiceRequest

Status = ServiceRequest.Status
Priority = ServiceRequest.Priority

LIST_URL = reverse("service_requests:request-list")

pytestmark = pytest.mark.django_db


def detail_url(request_id):
    return reverse("service_requests:request-detail", args=[request_id])


def ids(response):
    """Sorted ids on the current page of a paginated list response."""
    return sorted(item["id"] for item in response.data["results"])


@pytest.fixture
def jobs(make_request, customer, other_customer, technician, other_technician):
    """A small, realistic data set:

    - a_new:      customer A, not assigned yet
    - a_assigned: customer A, assigned to technician A
    - b_assigned: customer B, assigned to technician B
    - b_done:     customer B, completed by technician A
    """
    return {
        "a_new": make_request(title="A new", customer=customer),
        "a_assigned": make_request(
            title="A assigned",
            customer=customer,
            status=Status.ASSIGNED,
            technician=technician,
        ),
        "b_assigned": make_request(
            title="B assigned",
            customer=other_customer,
            status=Status.ASSIGNED,
            technician=other_technician,
        ),
        "b_done": make_request(
            title="B done",
            customer=other_customer,
            status=Status.COMPLETED,
            technician=technician,
        ),
    }


# --- Authentication ---------------------------------------------------------


def test_unauthenticated_list_returns_401(api_client):
    response = api_client.get(LIST_URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_unauthenticated_create_returns_401(api_client):
    response = api_client.post(
        LIST_URL, {"title": "x", "address": "y"}, format="json"
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


# --- Visibility: lists ----------------------------------------------------------


def test_customer_list_contains_only_own_requests(client_for, customer, jobs):
    response = client_for(customer).get(LIST_URL)

    assert response.status_code == status.HTTP_200_OK
    assert ids(response) == sorted([jobs["a_new"].id, jobs["a_assigned"].id])


def test_technician_list_contains_only_assigned_requests(
    client_for, technician, jobs
):
    response = client_for(technician).get(LIST_URL)

    assert response.status_code == status.HTTP_200_OK
    assert ids(response) == sorted([jobs["a_assigned"].id, jobs["b_done"].id])


def test_manager_list_contains_all_requests(client_for, manager, jobs):
    response = client_for(manager).get(LIST_URL)

    assert response.status_code == status.HTTP_200_OK
    assert ids(response) == sorted(job.id for job in jobs.values())


def test_list_is_newest_first(client_for, manager, jobs):
    response = client_for(manager).get(LIST_URL)

    returned = [item["id"] for item in response.data["results"]]
    assert returned == [
        jobs["b_done"].id,
        jobs["b_assigned"].id,
        jobs["a_assigned"].id,
        jobs["a_new"].id,
    ]


def test_list_does_not_run_a_query_per_request(
    client_for, manager, jobs, django_assert_max_num_queries
):
    client = client_for(manager)

    # 1 query to load the user from the token, 1 to count rows for
    # pagination, 1 for the page with customer and technician joined.
    with django_assert_max_num_queries(3):
        response = client.get(LIST_URL)

    assert len(response.data["results"]) == 4


# --- Visibility: detail -------------------------------------------------------


def test_customer_can_view_own_request(client_for, customer, jobs):
    response = client_for(customer).get(detail_url(jobs["a_assigned"].id))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["title"] == "A assigned"


def test_customer_gets_404_for_another_customers_request(client_for, customer, jobs):
    response = client_for(customer).get(detail_url(jobs["b_assigned"].id))

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_technician_gets_404_for_request_not_assigned_to_them(
    client_for, technician, jobs
):
    response = client_for(technician).get(detail_url(jobs["b_assigned"].id))

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_technician_gets_404_for_unassigned_request(client_for, technician, jobs):
    response = client_for(technician).get(detail_url(jobs["a_new"].id))

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_manager_can_view_any_request(client_for, manager, jobs):
    response = client_for(manager).get(detail_url(jobs["b_assigned"].id))

    assert response.status_code == status.HTTP_200_OK


def test_detail_response_shape(client_for, customer, technician, jobs):
    response = client_for(customer).get(detail_url(jobs["a_assigned"].id))

    data = response.data
    assert set(data) == {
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
    }
    assert data["status"] == Status.ASSIGNED
    assert data["customer"] == {
        "id": customer.id,
        "username": customer.username,
        "first_name": "",
        "last_name": "",
    }
    assert data["technician"]["id"] == technician.id
    assert "email" not in data["customer"]  # no private details leak


# --- Create ---------------------------------------------------------------


def test_customer_creates_request_as_new_and_unassigned(client_for, customer):
    response = client_for(customer).post(
        LIST_URL,
        {
            "title": "Boiler makes noise",
            "description": "Loud banging when the heating starts.",
            "address": "5 Oak Road",
            "priority": Priority.HIGH,
        },
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    created = ServiceRequest.objects.get(pk=response.data["id"])
    assert created.status == Status.NEW
    assert created.technician is None
    assert created.customer == customer
    assert created.priority == Priority.HIGH


def test_create_ignores_owner_status_and_technician_in_body(
    client_for, customer, other_customer, technician
):
    response = client_for(customer).post(
        LIST_URL,
        {
            "title": "Sneaky request",
            "address": "5 Oak Road",
            "customer": other_customer.id,
            "status": Status.COMPLETED,
            "technician": technician.id,
        },
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    created = ServiceRequest.objects.get(pk=response.data["id"])
    assert created.customer == customer  # from the token, not the body
    assert created.status == Status.NEW
    assert created.technician is None


@pytest.mark.parametrize("role_fixture", ["technician", "manager"])
def test_only_customers_can_create(client_for, request, role_fixture):
    user = request.getfixturevalue(role_fixture)

    response = client_for(user).post(
        LIST_URL, {"title": "x", "address": "y"}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not ServiceRequest.objects.exists()


@pytest.mark.parametrize("missing", ["title", "address"])
def test_create_requires_title_and_address(client_for, customer, missing):
    payload = {"title": "Leaking tap", "address": "5 Oak Road"}
    del payload[missing]

    response = client_for(customer).post(LIST_URL, payload, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert missing in response.data


def test_create_rejects_unknown_priority(client_for, customer):
    response = client_for(customer).post(
        LIST_URL,
        {"title": "x", "address": "y", "priority": "whenever"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "priority" in response.data


# --- Edit details ---------------------------------------------------------


def test_customer_can_edit_own_new_request(client_for, customer, jobs):
    response = client_for(customer).patch(
        detail_url(jobs["a_new"].id), {"priority": Priority.URGENT}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    jobs["a_new"].refresh_from_db()
    assert jobs["a_new"].priority == Priority.URGENT


def test_customer_cannot_edit_own_request_once_assigned(client_for, customer, jobs):
    response = client_for(customer).patch(
        detail_url(jobs["a_assigned"].id), {"title": "Changed"}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "only edit a request while it is new" in str(response.data["detail"])


def test_customer_gets_404_editing_another_customers_request(
    client_for, other_customer, jobs
):
    response = client_for(other_customer).patch(
        detail_url(jobs["a_new"].id), {"title": "Changed"}, format="json"
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_technician_cannot_edit_details_of_assigned_request(
    client_for, technician, jobs
):
    response = client_for(technician).patch(
        detail_url(jobs["a_assigned"].id), {"priority": Priority.LOW}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_manager_can_edit_any_open_request(client_for, manager, jobs):
    response = client_for(manager).patch(
        detail_url(jobs["b_assigned"].id), {"priority": Priority.URGENT}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    jobs["b_assigned"].refresh_from_db()
    assert jobs["b_assigned"].priority == Priority.URGENT


def test_manager_can_replace_details_with_put(client_for, manager, jobs):
    response = client_for(manager).put(
        detail_url(jobs["a_new"].id),
        {"title": "Replaced", "address": "9 Elm Road", "priority": Priority.LOW},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    jobs["a_new"].refresh_from_db()
    assert jobs["a_new"].title == "Replaced"
    assert jobs["a_new"].description == ""


def test_closed_request_cannot_be_edited_even_by_manager(client_for, manager, jobs):
    response = client_for(manager).patch(
        detail_url(jobs["b_done"].id), {"title": "Changed"}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "cannot be edited" in str(response.data["detail"])


def test_edit_cannot_change_status_or_technician(client_for, manager, technician, jobs):
    response = client_for(manager).patch(
        detail_url(jobs["a_new"].id),
        {"status": Status.COMPLETED, "technician": technician.id},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    jobs["a_new"].refresh_from_db()
    assert jobs["a_new"].status == Status.NEW
    assert jobs["a_new"].technician is None


# --- Delete is not offered -----------------------------------------------------


@pytest.mark.parametrize("role_fixture", ["customer", "technician", "manager"])
def test_delete_is_not_allowed(client_for, request, jobs, role_fixture):
    user = request.getfixturevalue(role_fixture)

    response = client_for(user).delete(detail_url(jobs["a_assigned"].id))

    assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert ServiceRequest.objects.filter(pk=jobs["a_assigned"].id).exists()


# --- visible_to edge cases ------------------------------------------------------


def test_visible_to_returns_nothing_for_anonymous_user(jobs):
    assert not ServiceRequest.objects.visible_to(AnonymousUser()).exists()


def test_visible_to_returns_nothing_for_unknown_role(make_user, jobs):
    odd_user = make_user("odd", role="auditor")

    assert not ServiceRequest.objects.visible_to(odd_user).exists()
