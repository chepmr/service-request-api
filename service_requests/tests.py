import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.forms import modelform_factory

from service_requests.models import ServiceRequest

Status = ServiceRequest.Status
Priority = ServiceRequest.Priority


# --- Defaults and display -------------------------------------------------


def test_new_request_has_sensible_defaults(make_request, customer):
    request = make_request()

    assert request.status == Status.NEW
    assert request.priority == Priority.NORMAL
    assert request.technician is None
    assert request.customer == customer
    assert request.created_at is not None
    assert request.updated_at is not None


def test_str_shows_id_title_and_status(make_request):
    request = make_request(title="Leaking tap")

    assert str(request) == f"#{request.pk} Leaking tap (New)"


def test_requests_are_listed_newest_first(make_request):
    first = make_request(title="First")
    second = make_request(title="Second")

    assert list(ServiceRequest.objects.all()) == [second, first]


# --- Validation in clean() ------------------------------------------------


def test_valid_new_request_passes_validation(make_request):
    make_request().full_clean()


def test_valid_assigned_request_passes_validation(make_request, technician):
    make_request(status=Status.ASSIGNED, technician=technician).full_clean()


def test_customer_must_have_customer_role(make_request, technician):
    request = make_request(customer=technician)

    with pytest.raises(ValidationError) as exc:
        request.full_clean()

    assert "customer" in exc.value.message_dict


def test_technician_must_have_technician_role(make_request, manager):
    request = make_request(technician=manager)

    with pytest.raises(ValidationError) as exc:
        request.full_clean()

    assert "technician" in exc.value.message_dict


@pytest.mark.parametrize(
    "status", [Status.ASSIGNED, Status.IN_PROGRESS, Status.COMPLETED]
)
def test_working_statuses_require_a_technician(make_request, status):
    request = make_request(status=status)

    with pytest.raises(ValidationError) as exc:
        request.full_clean()

    assert "technician" in exc.value.message_dict


@pytest.mark.parametrize("status", [Status.NEW, Status.CANCELLED])
def test_new_and_cancelled_do_not_require_a_technician(make_request, status):
    make_request(status=status).full_clean()


def test_invalid_priority_is_rejected(make_request):
    request = make_request(priority="whenever")

    with pytest.raises(ValidationError) as exc:
        request.full_clean()

    assert "priority" in exc.value.message_dict


# --- Deleting related users -------------------------------------------------


def test_customer_with_requests_cannot_be_deleted(make_request, customer):
    make_request()

    with pytest.raises(ProtectedError):
        customer.delete()


def test_technician_with_requests_cannot_be_deleted(make_request, technician):
    make_request(status=Status.ASSIGNED, technician=technician)

    with pytest.raises(ProtectedError):
        technician.delete()


def test_users_without_requests_can_be_deleted(customer, technician):
    customer.delete()
    technician.delete()


# --- Choice limits used by forms and the admin ---------------------------


ServiceRequestForm = modelform_factory(
    ServiceRequest, fields=["title", "address", "customer", "technician"]
)


def test_technician_dropdown_offers_only_technicians(
    customer, technician, manager
):
    form = ServiceRequestForm()

    assert list(form.fields["technician"].queryset) == [technician]


def test_customer_dropdown_offers_only_customers(customer, technician, manager):
    form = ServiceRequestForm()

    assert list(form.fields["customer"].queryset) == [customer]


# --- Admin ----------------------------------------------------------------------


def test_admin_list_filters_by_status(admin_client, make_request, technician):
    make_request(title="Open job")
    make_request(title="Taken job", status=Status.ASSIGNED, technician=technician)

    response = admin_client.get(
        "/admin/service_requests/servicerequest/?status__exact=new"
    )

    assert response.status_code == 200
    assert b"Open job" in response.content
    assert b"Taken job" not in response.content


def test_admin_search_matches_description(admin_client, make_request):
    make_request(title="Job one", description="Gas boiler makes noise")
    make_request(title="Job two", description="Window will not close")

    response = admin_client.get(
        "/admin/service_requests/servicerequest/?q=boiler"
    )

    assert response.status_code == 200
    assert b"Job one" in response.content
    assert b"Job two" not in response.content


def test_admin_rejects_assigned_request_without_technician(admin_client, customer):
    response = admin_client.post(
        "/admin/service_requests/servicerequest/add/",
        {
            "title": "No one assigned",
            "address": "2 High Street",
            "priority": Priority.NORMAL,
            "status": Status.ASSIGNED,
            "customer": customer.pk,
            "technician": "",
        },
    )

    assert response.status_code == 200  # form re-displayed with errors
    assert not ServiceRequest.objects.exists()
    assert b"needs an assigned technician" in response.content
