"""Super-admin settings (Phase 1 step 8): departments, terms, flags, freeze. Only super admins; everything logged."""

import uuid

import pytest
from sqlalchemy import select

from app.models import AuditLog
from conftest import bearer


def last(db, action: str) -> AuditLog:
    return db.scalar(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc()))


@pytest.fixture
def admin(make):
    return make.super_admin()


@pytest.mark.parametrize("path", ["/api/settings/departments", "/api/settings/terms", "/api/settings/flags", "/api/settings/freeze"])
def test_only_super_admins_reach_settings(client, make, path):
    department_admin = make.staff("dept_admin", make.department())
    assert client.get(path, headers=bearer(department_admin)).status_code == 403


def test_departments_are_added_renamed_with_a_reason_and_deactivated(client, admin, db):
    code = f"Z{uuid.uuid4().hex[:5].upper()}"
    created = client.post("/api/settings/departments", json={"code": code.lower(), "name": "Zoology"}, headers=bearer(admin))
    assert created.status_code == 201, created.text
    assert created.json()["code"] == code
    assert client.post("/api/settings/departments", json={"code": code, "name": "Again"}, headers=bearer(admin)).status_code == 409
    department_id = created.json()["id"]
    no_reason = client.patch(f"/api/settings/departments/{department_id}", json={"name": "Zoological Sciences"}, headers=bearer(admin))
    assert no_reason.status_code == 422
    renamed = client.patch(
        f"/api/settings/departments/{department_id}",
        json={"name": "Zoological Sciences", "active": False, "reason": "Renamed by the Academic Council."},
        headers=bearer(admin),
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["active"] is False
    entry = last(db, "settings.department.change")
    assert entry.before == {"name": "Zoology", "active": True}
    assert entry.reason == "Renamed by the Academic Council."
    listed = {row["code"]: row for row in client.get("/api/settings/departments", headers=bearer(admin)).json()}
    assert listed[code]["people"] == 0


def test_one_current_term_at_a_time(client, admin, db):
    suffix = uuid.uuid4().hex[:4]
    first = client.post(
        "/api/settings/terms",
        json={"name": f"2027-28 Odd {suffix}", "starts_on": "2027-07-15", "ends_on": "2027-12-31"},
        headers=bearer(admin),
    )
    second = client.post(
        "/api/settings/terms",
        json={"name": f"2027-28 Even {suffix}", "starts_on": "2028-01-05", "ends_on": "2028-05-31"},
        headers=bearer(admin),
    )
    assert first.status_code == second.status_code == 201
    bad = client.post(
        "/api/settings/terms",
        json={"name": f"Backwards {suffix}", "starts_on": "2028-01-05", "ends_on": "2027-01-01"},
        headers=bearer(admin),
    )
    assert bad.status_code == 422
    for term in (first.json(), second.json()):
        response = client.post(
            f"/api/settings/terms/{term['id']}/current", json={"reason": "The new term has started."}, headers=bearer(admin)
        )
        assert response.status_code == 200, response.text
    current = [term for term in client.get("/api/settings/terms", headers=bearer(admin)).json() if term["current"]]
    assert [term["id"] for term in current] == [second.json()["id"]]
    assert last(db, "settings.term.current").before == {"current": first.json()["name"]}


def test_flags_are_switched_with_a_note_and_unknown_ones_refused(client, admin, db):
    flags = {flag["key"]: flag for flag in client.get("/api/settings/flags", headers=bearer(admin)).json()}
    assert flags["judging.outside_room"]["enabled"] is False
    response = client.put(
        "/api/settings/flags/judging.outside_room", json={"enabled": True, "note": "Asked for by the Deans for CA2."}, headers=bearer(admin)
    )
    assert response.status_code == 204
    flags = {flag["key"]: flag for flag in client.get("/api/settings/flags", headers=bearer(admin)).json()}
    assert flags["judging.outside_room"]["enabled"] is True
    assert last(db, "settings.flag").reason == "Asked for by the Deans for CA2."
    unknown = client.put(
        "/api/settings/flags/make.everything.free", json={"enabled": True, "note": "Not a real switch at all."}, headers=bearer(admin)
    )
    assert unknown.status_code == 404
    client.put("/api/settings/flags/judging.outside_room", json={"enabled": False, "note": "Back to the default."}, headers=bearer(admin))


def test_the_freeze_is_the_same_switch_kpp_reads(client, admin):
    from app import cli

    on = client.put("/api/settings/freeze", json={"on": True, "reason": "Major Sem 7 panels this week."}, headers=bearer(admin))
    assert on.status_code == 200
    assert on.json()["on"] is True
    assert cli.main(["freeze", "status"]) == cli.FROZEN
    off = client.put("/api/settings/freeze", json={"on": False, "reason": "Panels are over, releases allowed."}, headers=bearer(admin))
    assert off.json()["on"] is False
    assert cli.main(["freeze", "status"]) == 0


def test_policy_values_are_bounded_and_logged(client, admin, db):
    values = {row["key"]: row for row in client.get("/api/settings/values", headers=bearer(admin)).json()}
    assert values["bank.similarity_threshold"]["value"] == 0.6
    url = "/api/settings/values/bank.similarity_threshold"
    assert client.put(url, json={"value": 2, "reason": "Typo in the council minutes."}, headers=bearer(admin)).status_code == 422
    assert client.put(url, json={"value": 0.65, "reason": "Council asked for fewer warnings."}, headers=bearer(admin)).status_code == 204
    assert last(db, "settings.value").before == {"value": 0.6}
    assert client.put(url, json={"value": 0.6, "reason": "Back to the policy number."}, headers=bearer(admin)).status_code == 204
    assert (
        client.put("/api/settings/values/no.such", json={"value": 1, "reason": "Does not exist at all."}, headers=bearer(admin)).status_code
        == 404
    )
