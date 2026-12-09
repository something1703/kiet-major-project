"""The developer console (Phase 5 step 3): developers only, one-hour sessions, read-only queries, previewed and logged
data fixes, and the activity log out of reach."""

import uuid

import pytest
from sqlalchemy import select

from app.models import AuditLog, Department, Person
from conftest import DEVELOPER_EMAIL, bearer


@pytest.fixture
def developer(make):
    found = make.session.scalar(select(Person).where(Person.email == DEVELOPER_EMAIL))
    return found or make.person("faculty", email=DEVELOPER_EMAIL)


def console_headers(client, person) -> dict[str, str]:
    opened = client.post("/api/console/session", headers=bearer(person))
    assert opened.status_code == 200, opened.text
    return {"Authorization": f"Bearer {opened.json()['token']}"}


def test_only_developers_open_the_console_and_web_sessions_do_not_work_there(client, make, developer):
    assert client.post("/api/console/session", headers=bearer(make.super_admin())).status_code == 403
    assert client.post("/api/console/query", json={"sql": "select 1"}, headers=bearer(developer)).status_code == 401
    headers = console_headers(client, developer)
    assert client.post("/api/console/query", json={"sql": "select 1 as one"}, headers=headers).json()["rows"] == [[1]]


@pytest.mark.parametrize(
    ("sql", "code"),
    [
        ("update department set name = 'x'", "not_read"),
        ("select * from audit_log", "forbidden_table"),
        ("select 1; select 2", "several"),
        ("drop table note", "ddl"),
    ],
)
def test_read_mode_refuses_what_it_should(client, developer, sql, code):
    headers = console_headers(client, developer)
    assert client.post("/api/console/query", json={"sql": sql}, headers=headers).json()["code"] == code


def test_read_mode_is_logged_and_cannot_write_even_through_a_function(client, developer, db):
    headers = console_headers(client, developer)
    result = client.post("/api/console/query", json={"sql": "select count(*) from department"}, headers=headers)
    assert result.status_code == 200
    assert db.scalar(select(AuditLog.action).where(AuditLog.actor_id == developer.id).order_by(AuditLog.id.desc())) == "console.query"
    sneaky = client.post(
        "/api/console/query", json={"sql": "with x as (update department set active = active returning 1) select * from x"}, headers=headers
    )
    assert sneaky.status_code == 422


def test_a_data_fix_is_previewed_then_committed_with_a_logged_reason(client, make, developer, db):
    department = make.department()
    headers = console_headers(client, developer)
    body = {
        "sql": f"update department set name = 'Renamed by console' where id = {department.id}",
        "reason": "Name typed wrongly at import.",
    }
    preview = client.post("/api/console/fix/preview", json=body, headers=headers).json()
    assert preview["count"] == 1 and not preview["committed"]
    db.expire_all()
    assert db.get(Department, department.id).name != "Renamed by console"
    wrong = client.post("/api/console/fix/commit", json={**body, "count": 2, "token": preview["token"]}, headers=headers)
    assert wrong.json()["code"] == "not_previewed"
    done = client.post("/api/console/fix/commit", json={**body, "count": 1, "token": preview["token"]}, headers=headers)
    assert done.status_code == 200, done.text
    db.expire_all()
    assert db.get(Department, department.id).name == "Renamed by console"
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "console.fix").order_by(AuditLog.id.desc()))
    assert entry.reason == "Name typed wrongly at import." and entry.after["rows"] == 1
    assert (
        client.post(
            "/api/console/fix/preview", json={"sql": "delete from audit_log", "reason": "Trying to hide something."}, headers=headers
        ).status_code
        == 403
    )
    roles = client.post(
        "/api/console/fix/preview",
        json={"sql": "update role_assignment set ended_at = now()", "reason": "Removing every super admin."},
        headers=headers,
    )
    assert roles.json()["code"] == "roles"
    assert client.post("/api/console/verify-log", headers=headers).json()["ok"]
    assert uuid.UUID(str(entry.actor_id)) == developer.id


def test_production_wants_cloudflare_access_unless_the_setting_turns_it_off(make):
    from app.config import Settings
    from app.errors import ApiError
    from app.services.console import check_access

    person = make.person("faculty", email="dev.person@gmail.com")
    behind_cloudflare = Settings.model_construct(environment="production", developer_emails=["dev.person@gmail.com"])
    with pytest.raises(ApiError) as refused:
        check_access(person, behind_cloudflare, None)
    assert refused.value.code == "access"
    check_access(person, behind_cloudflare, "Dev.Person@gmail.com")  # the verified Cloudflare email matches
    without = Settings.model_construct(
        environment="production", developer_emails=["dev.person@gmail.com"], console_requires_cloudflare_access=False
    )
    check_access(person, without, None)
    stranger = make.person("faculty")
    with pytest.raises(ApiError):
        check_access(stranger, without, None)  # still developers only
