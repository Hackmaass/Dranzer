"""On a developer's computer every role opens with one click. Nowhere else."""

from __future__ import annotations

import pytest

from app.config import Settings

DEMO = "/api/auth/officer/demo"
pytestmark = pytest.mark.memory_only


def _open(client, **who):
    return client.post(DEMO, json=who)


def test_the_page_can_offer_every_role_department_and_taluka(client, repo):
    offer = client.get(DEMO).json()
    assert [role["role"] for role in offer["roles"]] == [
        "district_head", "grievance_officer", "tahsildar", "department_officer", "field_worker"
    ]
    assert {d["department_id"] for d in offer["departments"]} == {d["department_id"] for d in repo.get_departments()}
    assert len(offer["talukas"]) == 16


@pytest.mark.parametrize("who, sees", [
    ({"role": "district_head"}, (None, None)),
    ({"role": "grievance_officer"}, (None, None)),
    ({"role": "tahsildar", "taluka": "Bhokar"}, (None, "Bhokar")),
    ({"role": "department_officer", "department_id": "D005"}, ("D005", None)),
    ({"role": "field_worker", "department_id": "D005"}, ("D005", None)),
])
def test_each_role_opens_without_a_password_and_keeps_its_limits(client, who, sees):
    first, again = _open(client, **who), _open(client, **who)
    assert first.status_code == 200, first.text
    officer = first.json()["officer"]
    assert (officer["role"], officer["department_id"], officer["taluka"]) == (who["role"], *sees)
    assert officer["must_change_password"] is False
    assert again.json()["officer"]["officer_id"] == officer["officer_id"]  # The same person comes back.
    me = client.get("/api/auth/officer/me", headers={"Authorization": f"Bearer {first.json()['access_token']}"})
    assert me.json()["role"] == who["role"]


def test_every_department_has_its_own_desk(client, repo):
    for department in repo.get_departments():
        answer = _open(client, role="department_officer", department_id=department["department_id"])
        assert answer.json()["officer"]["department_name"] == department["department_name"]


def test_a_role_without_its_department_is_refused(client):
    assert _open(client, role="department_officer").status_code == 422
    assert _open(client, role="tahsildar", taluka="Nowhere").status_code == 422
    assert _open(client, role="king").status_code == 422


@pytest.mark.parametrize("change", [
    {"app_env": "production"}, {"app_env": "staging"}, {"notification_mode": "live"},
    {"database_url": "postgresql://somewhere/live"}, {"supabase_url": "https://x.supabase.co", "supabase_service_role_key": "k"},
])
def test_no_other_server_has_this_door(client, settings, change):
    for name, value in change.items():
        setattr(settings, name, value)
    assert client.get(DEMO).status_code == 404
    assert _open(client, role="district_head").status_code == 404


def test_the_real_login_is_as_strict_as_before(client):
    _open(client, role="department_officer", department_id="D002")
    for password in ("", "demo", "password"):
        assert client.post("/api/auth/officer/login", json={"username": "demo.department.d002", "password": password}).status_code in (401, 422)
    assert Settings(app_env="production", database_url="").opens_roles is False
