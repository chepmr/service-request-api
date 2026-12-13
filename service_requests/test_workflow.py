"""Tests for the workflow actions: assign and status changes.

API tests cover what a client sees; the unit tests at the bottom cover
rules that the API alone cannot reach.
"""

import pytest
from django.db import transaction
from django.urls import reverse
from rest_framework import status

from service_requests import workflow
from service_requests.models import ServiceRequest

Status = ServiceRequest.Status

pytestmark = pytest.mark.django_db


def assign_url(request_id):
    return reverse("service_requests:request-assign", args=[request_id])


def status_url(request_id):
    return reverse("service_requests:request-change-status", args=[request_id])


def refreshed(service_request):
    service_request.refresh_from_db()
    return service_request


@pytest.fixture
def new_job(make_request):
    return make_request(title="Fix boiler")


@pytest.fixture
def assigned_job(make_request, technician):
    return make_request(
        title="Fix tap", status=Status.ASSIGNED, technician=technician
    )


@pytest.fixture
def started_job(make_request, technician):
    return make_request(
        title="Fix door", status=Status.IN_PROGRESS, technician=technician
    )


@pytest.fixture
def completed_job(make_request, technician):
    return make_request(
        title="Fixed window", status=Status.COMPLETED, technician=technician
    )


# --- The whole journey, end to end ---------------------------------------------


def test_request_goes_from_customer_to_manager_to_technician(
    client_for, customer, manager, technician
):
    as_customer = client_for(customer)
    as_manager = client_for(manager)
    as_technician = client_for(technician)

    created = as_customer.post(
        reverse("service_requests:request-list"),
        {"title": "No hot water", "address": "7 Birch Lane"},
        format="json",
    )
    job_id = created.data["id"]

    response = as_manager.post(
        assign_url(job_id), {"technician": technician.id}, format="json"
    )
    assert response.data["status"] == Status.ASSIGNED

    response = as_technician.post(
        status_url(job_id), {"status": Status.IN_PROGRESS}, format="json"
    )
    assert response.data["status"] == Status.IN_PROGRESS

    response = as_technician.post(
        status_url(job_id), {"status": Status.COMPLETED}, format="json"
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == Status.COMPLETED

    # The customer sees the finished job and who did it.
    response = as_customer.get(
        reverse("service_requests:request-detail", args=[job_id])
    )
    assert response.data["status"] == Status.COMPLETED
    assert response.data["technician"]["id"] == technician.id


# --- Assign -------------------------------------------------------------------


def test_manager_assigns_technician(client_for, manager, technician, new_job):
    response = client_for(manager).post(
        assign_url(new_job.id), {"technician": technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == Status.ASSIGNED
    assert response.data["technician"]["id"] == technician.id
    job = refreshed(new_job)
    assert job.status == Status.ASSIGNED
    assert job.technician == technician


def test_manager_can_reassign_before_work_starts(
    client_for, manager, other_technician, assigned_job
):
    response = client_for(manager).post(
        assign_url(assigned_job.id), {"technician": other_technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert refreshed(assigned_job).technician == other_technician


@pytest.mark.parametrize("job_fixture", ["started_job", "completed_job"])
def test_cannot_assign_once_work_has_started_or_finished(
    client_for, request, manager, other_technician, job_fixture
):
    job = request.getfixturevalue(job_fixture)
    before = job.status

    response = client_for(manager).post(
        assign_url(job.id), {"technician": other_technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert refreshed(job).status == before


def test_cannot_assign_cancelled_request(client_for, manager, technician, make_request):
    job = make_request(status=Status.CANCELLED)

    response = client_for(manager).post(
        assign_url(job.id), {"technician": technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize("not_a_technician", ["customer", "manager"])
def test_assigning_a_non_technician_returns_400(
    client_for, request, manager, new_job, not_a_technician
):
    user = request.getfixturevalue(not_a_technician)

    response = client_for(manager).post(
        assign_url(new_job.id), {"technician": user.id}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "not an active technician" in str(response.data["technician"])
    assert refreshed(new_job).status == Status.NEW


def test_assigning_an_inactive_technician_returns_400(
    client_for, manager, technician, new_job
):
    technician.is_active = False
    technician.save()

    response = client_for(manager).post(
        assign_url(new_job.id), {"technician": technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize("body", [{}, {"technician": 999999}, {"technician": "abc"}])
def test_assign_rejects_missing_or_unknown_technician(
    client_for, manager, new_job, body
):
    response = client_for(manager).post(assign_url(new_job.id), body, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "technician" in response.data


@pytest.mark.parametrize("role_fixture", ["customer", "technician"])
def test_only_managers_can_assign(
    client_for, request, assigned_job, other_technician, role_fixture
):
    user = request.getfixturevalue(role_fixture)

    response = client_for(user).post(
        assign_url(assigned_job.id), {"technician": other_technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert refreshed(assigned_job).technician != other_technician


def test_assign_unknown_request_returns_404(client_for, manager, technician):
    response = client_for(manager).post(
        assign_url(999999), {"technician": technician.id}, format="json"
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND


# --- Technician moves the job forward -------------------------------------------


def test_technician_starts_assigned_job(client_for, technician, assigned_job):
    response = client_for(technician).post(
        status_url(assigned_job.id), {"status": Status.IN_PROGRESS}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert refreshed(assigned_job).status == Status.IN_PROGRESS


def test_technician_completes_started_job(client_for, technician, started_job):
    response = client_for(technician).post(
        status_url(started_job.id), {"status": Status.COMPLETED}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert refreshed(started_job).status == Status.COMPLETED


def test_other_technician_cannot_change_the_job(
    client_for, other_technician, assigned_job
):
    response = client_for(other_technician).post(
        status_url(assigned_job.id), {"status": Status.IN_PROGRESS}, format="json"
    )

    # They cannot see it, so the API does not reveal that it exists.
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert refreshed(assigned_job).status == Status.ASSIGNED


def test_technician_cannot_skip_straight_to_completed(
    client_for, technician, assigned_job
):
    response = client_for(technician).post(
        status_url(assigned_job.id), {"status": Status.COMPLETED}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert refreshed(assigned_job).status == Status.ASSIGNED


def test_technician_cannot_cancel(client_for, technician, assigned_job):
    response = client_for(technician).post(
        status_url(assigned_job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


# --- Impossible moves return 400 (acceptance criteria) --------------------------


def test_new_to_completed_returns_400(client_for, manager, new_job):
    response = client_for(manager).post(
        status_url(new_job.id), {"status": Status.COMPLETED}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Cannot change status from 'New' to 'Completed'" in str(
        response.data["status"]
    )
    assert refreshed(new_job).status == Status.NEW


def test_completed_to_in_progress_returns_400(client_for, technician, completed_job):
    response = client_for(technician).post(
        status_url(completed_job.id), {"status": Status.IN_PROGRESS}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert refreshed(completed_job).status == Status.COMPLETED


def test_completed_request_cannot_be_cancelled(client_for, manager, completed_job):
    response = client_for(manager).post(
        status_url(completed_job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize("target", [Status.NEW, Status.ASSIGNED, "done", ""])
def test_status_action_rejects_statuses_it_cannot_set(
    client_for, manager, new_job, target
):
    response = client_for(manager).post(
        status_url(new_job.id), {"status": target}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "status" in response.data


def test_status_action_requires_a_status(client_for, manager, new_job):
    response = client_for(manager).post(status_url(new_job.id), {}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


# --- Cancelling -----------------------------------------------------------------


@pytest.mark.parametrize("job_fixture", ["new_job", "assigned_job"])
def test_customer_cancels_own_request_before_work_starts(
    client_for, request, customer, job_fixture
):
    job = request.getfixturevalue(job_fixture)

    response = client_for(customer).post(
        status_url(job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert refreshed(job).status == Status.CANCELLED


def test_customer_cannot_cancel_once_work_has_started(
    client_for, customer, started_job
):
    response = client_for(customer).post(
        status_url(started_job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "cannot change the status from 'In progress'" in str(
        response.data["detail"]
    )
    assert refreshed(started_job).status == Status.IN_PROGRESS


def test_customer_cannot_cancel_someone_elses_request(
    client_for, other_customer, new_job
):
    response = client_for(other_customer).post(
        status_url(new_job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert refreshed(new_job).status == Status.NEW


def test_customer_cannot_start_work(client_for, customer, assigned_job):
    response = client_for(customer).post(
        status_url(assigned_job.id), {"status": Status.IN_PROGRESS}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.parametrize("job_fixture", ["new_job", "assigned_job", "started_job"])
def test_manager_can_cancel_any_open_request(client_for, request, manager, job_fixture):
    job = request.getfixturevalue(job_fixture)

    response = client_for(manager).post(
        status_url(job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    assert refreshed(job).status == Status.CANCELLED


def test_manager_cannot_do_the_technicians_work(client_for, manager, assigned_job):
    response = client_for(manager).post(
        status_url(assigned_job.id), {"status": Status.IN_PROGRESS}, format="json"
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_cancelled_request_is_final(client_for, customer, new_job):
    client = client_for(customer)
    client.post(status_url(new_job.id), {"status": Status.CANCELLED}, format="json")

    response = client.post(
        status_url(new_job.id), {"status": Status.CANCELLED}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


# --- Unit tests for rules the API cannot reach ----------------------------------


def test_change_status_rejects_technician_who_is_not_assigned(
    other_technician, assigned_job
):
    with pytest.raises(workflow.NotAllowed):
        workflow.change_status(assigned_job, Status.IN_PROGRESS, user=other_technician)


def test_change_status_rejects_customer_who_does_not_own_request(
    other_customer, new_job
):
    with pytest.raises(workflow.NotAllowed):
        workflow.change_status(new_job, Status.CANCELLED, user=other_customer)


def test_assign_rejects_non_manager(customer, technician, new_job):
    with pytest.raises(workflow.NotAllowed):
        workflow.assign(new_job, technician, user=customer)


# transaction=True: run without pytest-django's usual wrapping transaction,
# so the code really is outside one.
@pytest.mark.django_db(transaction=True)
def test_locked_must_run_inside_a_transaction(new_job):
    with pytest.raises(RuntimeError):
        workflow.locked(new_job)


def test_locked_returns_fresh_copy_inside_a_transaction(new_job):
    ServiceRequest.objects.filter(pk=new_job.pk).update(title="Changed elsewhere")

    with transaction.atomic():
        fresh = workflow.locked(new_job)

    assert fresh.title == "Changed elsewhere"


def test_every_transition_target_is_settable():
    targets = {target for _, target in workflow.TRANSITIONS}

    assert set(workflow.SETTABLE_STATUSES) == targets
    assert Status.ASSIGNED not in targets  # only `assign` sets it
    assert Status.NEW not in targets  # nothing returns a request to new
