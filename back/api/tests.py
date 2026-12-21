from datetime import datetime

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from freezegun.api import freeze_time
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from users.models import User


@pytest.fixture
def setup_rest(admin_factory):
    admin = admin_factory()
    Token.objects.create(user=admin, key="testtoken")

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Token testtoken")

    return client


@pytest.mark.django_db
def test_wrong_token_request(setup_rest):
    client = APIClient()
    # wrong token
    client.credentials(HTTP_AUTHORIZATION="Token testtoken1")

    response = client.get(reverse("api:employees"), format="json")
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid token."}

    # No token at all
    client = APIClient()
    response = client.get(reverse("api:employees"), format="json")
    assert response.status_code == 401
    assert response.json() == {
        "detail": "Authentication credentials were not provided."
    }


@pytest.mark.django_db
def test_session_request(client, admin_factory):
    # Only token allowed, so this should fail
    admin = admin_factory()
    client.force_login(admin)

    response = client.get(reverse("api:employees"))
    assert response.status_code == 401
    assert response.json() == {
        "detail": "Authentication credentials were not provided."
    }


@pytest.mark.django_db
@override_settings(API_ACCESS=False)
@pytest.mark.urls("api.urls")
def test_api_disabled():
    client = APIClient()

    response = client.get("/api/employees/", format="json")
    assert response.status_code == 404


@pytest.mark.django_db
def test_only_admin_tokens_are_valid(new_hire_factory):
    new_hire = new_hire_factory()
    Token.objects.create(user=new_hire, key="testtoken")

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Token testtoken")

    response = client.get(reverse("api:employees"), format="json")
    assert response.status_code == 403
    assert response.json() == {
        "detail": "You do not have permission to perform this action."
    }


@pytest.mark.django_db
def test_employees_endpoint(setup_rest, new_hire_factory):
    new_hire = new_hire_factory()

    client = setup_rest

    response = client.get(reverse("api:employees"), format="json")
    # Getting the second one as the first one was created with the token
    assert response.json()[1] == {
        "id": new_hire.id,
        "first_name": new_hire.first_name,
        "last_name": new_hire.last_name,
        "email": new_hire.email,
    }


@pytest.mark.django_db
@freeze_time("2024-06-15")
def test_employees_endpoint_filter_by_status(setup_rest, employee_factory):
    current = employee_factory()
    leaving = employee_factory(termination_date=datetime(2024, 6, 20).date())
    former = employee_factory(termination_date=datetime(2024, 6, 14).date())

    client = setup_rest

    def employee_ids(status):
        response = client.get(reverse("api:employees"), {"status": status})
        return {employee["id"] for employee in response.json()}

    assert {current.id, leaving.id, former.id} <= employee_ids("all")
    assert {current.id, leaving.id} <= employee_ids("active")
    assert former.id not in employee_ids("active")
    assert employee_ids("offboarded") == {former.id}

    response = client.get(reverse("api:employees"), {"status": "unknown"})
    assert response.status_code == 400


@pytest.mark.django_db
def test_sequences_endpoint(setup_rest, sequence_factory):
    client = setup_rest

    seq1 = sequence_factory()
    seq2 = sequence_factory()

    response = client.get(reverse("api:sequences"), format="json")
    assert response.json() == [
        {"id": seq1.id, "name": seq1.name},
        {"id": seq2.id, "name": seq2.name},
    ]


@pytest.mark.django_db
def test_create_new_hire_endpoint(setup_rest, sequence_factory):
    client = setup_rest

    seq1 = sequence_factory()

    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "sequences": [seq1.id],
            "role": 0,
        },
        format="json",
    )
    assert response.status_code == 201
    # We already have the user with the token + this new hire
    assert User.objects.count() == 2
    assert User.objects.filter(role=get_user_model().Role.NEWHIRE).count() == 1


@pytest.mark.django_db
def test_offboard_user_endpoint(
    setup_rest, new_hire_factory, offboarding_sequence_factory
):
    client = setup_rest

    user = new_hire_factory()

    seq1 = offboarding_sequence_factory()

    response = client.post(
        reverse("api:offboarding"),
        data={
            "user": user.id,
            "termination_date": "2030-04-04",
            "sequences": [seq1.id],
        },
        format="json",
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.termination_date is not None


@pytest.mark.django_db
def test_offboard_user_endpoint_past_termination_date(
    setup_rest, new_hire_factory, offboarding_sequence_factory
):
    client = setup_rest

    user = new_hire_factory()
    seq1 = offboarding_sequence_factory()

    response = client.post(
        reverse("api:offboarding"),
        data={
            "user": user.id,
            "termination_date": "2020-01-01",
            "sequences": [seq1.id],
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {
        "termination_date": ["You cannot set an offboarding date in the past."]
    }


@pytest.mark.django_db
def test_offboard_user_endpoint_invalid_sequence_id(setup_rest, new_hire_factory):
    client = setup_rest

    user = new_hire_factory()

    response = client.post(
        reverse("api:offboarding"),
        data={
            "user": user.id,
            "termination_date": "2030-04-04",
            "sequences": [99999],
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {"sequences": ["Not all sequence ids are valid."]}


@pytest.mark.django_db
def test_offboard_user_endpoint_non_offboarding_sequence(
    setup_rest, new_hire_factory, sequence_factory
):
    client = setup_rest

    user = new_hire_factory()
    seq1 = sequence_factory()

    response = client.post(
        reverse("api:offboarding"),
        data={
            "user": user.id,
            "termination_date": "2030-04-04",
            "sequences": [seq1.id],
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {"sequences": ["Not all sequence ids are valid."]}


@pytest.mark.django_db
def test_offboard_user_endpoint_admin_user(
    setup_rest, admin_factory, offboarding_sequence_factory
):
    client = setup_rest

    admin = admin_factory()
    seq1 = offboarding_sequence_factory()

    response = client.post(
        reverse("api:offboarding"),
        data={
            "user": admin.id,
            "termination_date": "2030-04-04",
            "sequences": [seq1.id],
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {
        "user": [f'Invalid pk "{admin.id}" - object does not exist.']
    }


@pytest.mark.django_db
def test_create_new_hire_with_invalid_options(setup_rest, sequence_factory):
    client = setup_rest

    seq1 = sequence_factory()

    # Buddy does not exist
    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "sequences": [seq1.id],
            "buddy": 1999999,
            "role": 0,
        },
        format="json",
    )
    assert response.status_code == 400
    assert User.objects.count() == 1

    assert response.json() == {
        "buddy": ['Invalid pk "1999999" - object does not exist.']
    }

    # Timezone does not exist
    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "sequences": [seq1.id],
            "timezone": "falsetimezone",
            "role": 0,
        },
        format="json",
    )
    assert response.status_code == 400
    assert User.objects.count() == 1

    assert response.json() == {"timezone": ['"falsetimezone" is not a valid choice.']}

    # Sequence does not exist
    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "sequences": [2412343434],
            "role": 0,
        },
        format="json",
    )
    assert response.status_code == 400
    assert User.objects.count() == 1

    # Role was not provided
    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "sequences": [2412343434],
            "role": 0,
        },
        format="json",
    )
    assert response.status_code == 400
    assert User.objects.count() == 1

    assert response.json() == {"sequences": ["Not all sequence ids are valid."]}


@pytest.mark.django_db
@freeze_time("2022-05-13 08:00:00")
def test_create_new_hire_with_buddy_and_manager(setup_rest, admin_factory, mailoutbox):
    client = setup_rest

    admin1 = admin_factory()
    admin2 = admin_factory()
    # No emails
    assert len(mailoutbox) == 0

    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "buddy": admin1.id,
            "manager": admin2.id,
            "role": 0,
        },
        format="json",
    )
    assert len(mailoutbox) == 1
    assert "Welcome to" in mailoutbox[0].subject
    assert len(mailoutbox[0].to) == 1
    assert mailoutbox[0].to[0] == "john@chiefonboarding.com"

    assert response.status_code == 201
    assert User.objects.count() == 4

    new_hire = User.objects.latest("id")
    assert new_hire.buddy == admin1


@pytest.mark.django_db
def test_create_admin_user(setup_rest, mailoutbox):
    client = setup_rest

    # No emails
    assert len(mailoutbox) == 0

    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "role": 1,
        },
        format="json",
    )
    assert len(mailoutbox) == 1
    assert "Your login credentials" in mailoutbox[0].subject
    assert len(mailoutbox[0].to) == 1
    assert mailoutbox[0].to[0] == "john@chiefonboarding.com"

    assert response.status_code == 201
    assert User.objects.count() == 2

    user = User.objects.latest("id")
    assert user.is_admin


@pytest.mark.django_db
def test_create_other_user(setup_rest):
    client = setup_rest

    response = client.post(
        reverse("api:users"),
        data={
            "first_name": "john",
            "last_name": "Do",
            "email": "john@chiefonboarding.com",
            "role": 3,
        },
        format="json",
    )
    assert response.status_code == 201
    assert User.objects.count() == 2

    user = User.objects.latest("id")
    assert user.role == User.Role.OTHER
