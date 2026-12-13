import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


def test_project_uses_custom_user_model():
    assert User._meta.label == "accounts.User"


@pytest.mark.django_db
def test_new_user_defaults_to_customer_role():
    user = User.objects.create_user(username="alice", password="pass12345!")

    assert user.role == User.Role.CUSTOMER
    assert user.is_customer
    assert not user.is_technician
    assert not user.is_manager


@pytest.mark.django_db
def test_user_keeps_assigned_role():
    tech = User.objects.create_user(
        username="tom", password="pass12345!", role=User.Role.TECHNICIAN
    )
    tech.refresh_from_db()

    assert tech.role == User.Role.TECHNICIAN
    assert tech.is_technician


@pytest.mark.django_db
def test_str_shows_username_and_role():
    manager = User.objects.create_user(
        username="mia", password="pass12345!", role=User.Role.MANAGER
    )

    assert str(manager) == "mia (Manager)"


@pytest.mark.django_db
def test_admin_login_page_loads(client):
    response = client.get("/admin/login/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_admin_user_list_shows_role_filter(admin_client):
    User.objects.create_user(username="tom", role=User.Role.TECHNICIAN)

    response = admin_client.get("/admin/accounts/user/?role__exact=technician")

    assert response.status_code == 200
    assert b"tom" in response.content
