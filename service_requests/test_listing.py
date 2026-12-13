"""Tests for listing: filters, search, ordering and pagination."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse
from rest_framework import status

from service_requests.models import ServiceRequest

Status = ServiceRequest.Status
Priority = ServiceRequest.Priority

LIST_URL = reverse("service_requests:request-list")

pytestmark = pytest.mark.django_db


def titles(response):
    """Titles on the current page, in the order the API returned them."""
    assert response.status_code == status.HTTP_200_OK, response.data
    return [item["title"] for item in response.data["results"]]


def set_created(service_request, year, month, day):
    """auto_now_add ignores values passed on create, so set it with update()."""
    when = datetime(year, month, day, 12, 0, tzinfo=timezone.utc)
    ServiceRequest.objects.filter(pk=service_request.pk).update(created_at=when)


@pytest.fixture
def board(make_request, customer, other_customer, technician, other_technician):
    """Six requests with a spread of statuses, priorities, people and dates."""
    jobs = {
        "boiler": make_request(
            title="Boiler not heating",
            description="No hot water since Monday",
            priority=Priority.HIGH,
        ),
        "tap": make_request(
            title="Leaking tap",
            description="Kitchen tap drips; the boiler cupboard is wet",
            priority=Priority.LOW,
        ),
        "door": make_request(
            title="Door lock stuck",
            address="12 Boiler House Road",
            priority=Priority.URGENT,
            status=Status.ASSIGNED,
            technician=technician,
        ),
        "window": make_request(
            title="Window will not close",
            priority=Priority.NORMAL,
            status=Status.IN_PROGRESS,
            technician=technician,
        ),
        "light": make_request(
            title="Light flickers",
            customer=other_customer,
            priority=Priority.HIGH,
            status=Status.ASSIGNED,
            technician=other_technician,
        ),
        "fence": make_request(
            title="Fence repair",
            customer=other_customer,
            priority=Priority.URGENT,
            status=Status.COMPLETED,
            technician=other_technician,
        ),
    }
    set_created(jobs["boiler"], 2026, 12, 1)
    set_created(jobs["tap"], 2026, 12, 3)
    set_created(jobs["door"], 2026, 12, 5)
    set_created(jobs["window"], 2026, 12, 7)
    set_created(jobs["light"], 2026, 12, 9)
    set_created(jobs["fence"], 2026, 12, 11)
    return jobs


@pytest.fixture
def as_manager(client_for, manager):
    return client_for(manager)


# --- Filters -------------------------------------------------------------------


def test_filter_by_status_and_priority(as_manager, board):
    response = as_manager.get(LIST_URL, {"status": "new", "priority": "high"})

    assert titles(response) == ["Boiler not heating"]


def test_filter_by_several_statuses(as_manager, board):
    response = as_manager.get(LIST_URL, {"status": ["assigned", "in_progress"]})

    assert sorted(titles(response)) == [
        "Door lock stuck",
        "Light flickers",
        "Window will not close",
    ]


def test_filter_by_several_priorities(as_manager, board):
    response = as_manager.get(LIST_URL, {"priority": ["urgent", "low"]})

    assert sorted(titles(response)) == ["Door lock stuck", "Fence repair", "Leaking tap"]


def test_filter_by_technician(as_manager, technician, board):
    response = as_manager.get(LIST_URL, {"technician": technician.id})

    assert sorted(titles(response)) == ["Door lock stuck", "Window will not close"]


def test_filter_unassigned(as_manager, board):
    response = as_manager.get(LIST_URL, {"unassigned": "true"})

    assert sorted(titles(response)) == ["Boiler not heating", "Leaking tap"]


def test_filter_by_customer(as_manager, other_customer, board):
    response = as_manager.get(LIST_URL, {"customer": other_customer.id})

    assert sorted(titles(response)) == ["Fence repair", "Light flickers"]


def test_filter_by_creation_date_range(as_manager, board):
    response = as_manager.get(
        LIST_URL, {"created_after": "2026-12-03", "created_before": "2026-12-07"}
    )

    assert titles(response) == [
        "Window will not close",
        "Door lock stuck",
        "Leaking tap",
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"status": "done"},
        {"priority": "whenever"},
        {"technician": "abc"},
        {"created_after": "not-a-date"},
    ],
)
def test_invalid_filter_value_returns_400(as_manager, board, params):
    response = as_manager.get(LIST_URL, params)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert set(params) <= set(response.data)


def test_filters_cannot_reveal_other_customers_requests(
    client_for, customer, other_customer, board
):
    response = client_for(customer).get(LIST_URL, {"customer": other_customer.id})

    assert titles(response) == []


def test_technician_filter_cannot_reveal_other_technicians_jobs(
    client_for, technician, other_technician, board
):
    response = client_for(technician).get(
        LIST_URL, {"technician": other_technician.id}
    )

    assert titles(response) == []


# --- Search ---------------------------------------------------------------------


def test_search_matches_title_description_and_address(as_manager, board):
    response = as_manager.get(LIST_URL, {"search": "boiler"})

    # Title, description and address each match once; case is ignored.
    assert sorted(titles(response)) == [
        "Boiler not heating",
        "Door lock stuck",
        "Leaking tap",
    ]


def test_search_with_no_match_returns_empty_list(as_manager, board):
    response = as_manager.get(LIST_URL, {"search": "chimney"})

    assert response.data["count"] == 0
    assert titles(response) == []


def test_search_only_covers_requests_the_user_can_see(client_for, other_customer, board):
    response = client_for(other_customer).get(LIST_URL, {"search": "boiler"})

    assert titles(response) == []


def test_search_combines_with_filters(as_manager, board):
    response = as_manager.get(LIST_URL, {"search": "boiler", "status": "new"})

    assert sorted(titles(response)) == ["Boiler not heating", "Leaking tap"]


# --- Ordering -------------------------------------------------------------------


def test_default_order_is_newest_first(as_manager, board):
    response = as_manager.get(LIST_URL)

    assert titles(response) == [
        "Fence repair",
        "Light flickers",
        "Window will not close",
        "Door lock stuck",
        "Leaking tap",
        "Boiler not heating",
    ]


def test_order_by_newest_first_explicitly(as_manager, board):
    response = as_manager.get(LIST_URL, {"ordering": "-created_at"})

    assert titles(response)[0] == "Fence repair"
    assert titles(response)[-1] == "Boiler not heating"


def test_order_by_oldest_first(as_manager, board):
    response = as_manager.get(LIST_URL, {"ordering": "created_at"})

    assert titles(response)[0] == "Boiler not heating"
    assert titles(response)[-1] == "Fence repair"


def test_order_by_priority_uses_urgency_not_alphabet(as_manager, board):
    response = as_manager.get(LIST_URL, {"ordering": "-priority,created_at"})

    assert titles(response) == [
        "Door lock stuck",  # urgent, older
        "Fence repair",  # urgent, newer
        "Boiler not heating",  # high, older
        "Light flickers",  # high, newer
        "Window will not close",  # normal
        "Leaking tap",  # low
    ]


def test_order_by_priority_ascending_starts_with_low(as_manager, board):
    response = as_manager.get(LIST_URL, {"ordering": "priority"})

    assert titles(response)[0] == "Leaking tap"


def test_unknown_ordering_field_falls_back_to_default(as_manager, board):
    response = as_manager.get(LIST_URL, {"ordering": "customer__password"})

    assert titles(response)[0] == "Fence repair"


def test_equal_values_are_ordered_by_newest_id(as_manager, make_request):
    first = make_request(title="First")
    second = make_request(title="Second")
    third = make_request(title="Third")
    same_time = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    ServiceRequest.objects.update(created_at=same_time)

    response = as_manager.get(LIST_URL, {"ordering": "created_at"})

    assert [item["id"] for item in response.data["results"]] == [
        third.id,
        second.id,
        first.id,
    ]


# --- Pagination -----------------------------------------------------------------


@pytest.fixture
def many_requests(customer):
    ServiceRequest.objects.bulk_create(
        ServiceRequest(title=f"Job {n:03}", address="1 Main Street", customer=customer)
        for n in range(1, 26)
    )


def test_list_is_paginated_20_per_page(as_manager, many_requests):
    response = as_manager.get(LIST_URL)

    assert response.data["count"] == 25
    assert len(response.data["results"]) == 20
    assert response.data["previous"] is None
    assert "page=2" in response.data["next"]


def test_second_page_has_the_rest(as_manager, many_requests):
    response = as_manager.get(LIST_URL, {"page": 2})

    assert len(response.data["results"]) == 5
    assert response.data["next"] is None
    assert response.data["previous"] is not None


def test_pages_do_not_overlap_and_cover_everything(as_manager, many_requests):
    page_1 = as_manager.get(LIST_URL, {"page_size": 10, "page": 1}).data["results"]
    page_2 = as_manager.get(LIST_URL, {"page_size": 10, "page": 2}).data["results"]
    page_3 = as_manager.get(LIST_URL, {"page_size": 10, "page": 3}).data["results"]

    seen = [item["id"] for item in page_1 + page_2 + page_3]
    assert len(seen) == len(set(seen)) == 25


def test_client_can_choose_page_size(as_manager, many_requests):
    response = as_manager.get(LIST_URL, {"page_size": 5})

    assert len(response.data["results"]) == 5
    assert response.data["count"] == 25


def test_page_size_is_capped_at_100(as_manager, customer):
    ServiceRequest.objects.bulk_create(
        ServiceRequest(title=f"Job {n}", address="x", customer=customer)
        for n in range(105)
    )

    response = as_manager.get(LIST_URL, {"page_size": 1000})

    assert len(response.data["results"]) == 100


def test_page_past_the_end_returns_404(as_manager, many_requests):
    response = as_manager.get(LIST_URL, {"page": 99})

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_count_reflects_filters(as_manager, board):
    response = as_manager.get(LIST_URL, {"status": "assigned"})

    assert response.data["count"] == 2
