"""Signing in with Google, our session tokens, consent (Phase 1 step 4 and its acceptance checklist)."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app import auth
from app.config import get_settings
from app.models import AuditLog, Person
from conftest import EXTERNAL_EMAIL, bearer

CLIENT_ID = "test-client.apps.googleusercontent.com"
GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeGoogleKeys:
    def get_signing_key_from_jwt(self, _token: str):
        return type("Key", (), {"key": GOOGLE_KEY.public_key()})()


@pytest.fixture(autouse=True)
def google(monkeypatch):
    monkeypatch.setattr(auth, "_google_keys", lambda: FakeGoogleKeys())


def google_token(email: str, **overrides: object) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1234567890",
        "email": email,
        "email_verified": True,
        "hd": "kiet.edu",
        "name": "Signed In Person",
        "iat": now,
        "exp": now + 300,
        **overrides,
    }
    claims = {key: value for key, value in claims.items() if value is not None}
    return jwt.encode(claims, GOOGLE_KEY, algorithm="RS256")


def sign_in(client, credential: str):
    return client.post("/api/auth/google", json={"credential": credential})


def last_entry(db, action: str) -> AuditLog | None:
    return db.scalar(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc()))


# ---------- Google sign-in ----------


def test_a_listed_kiet_account_signs_in_and_the_session_works(client, make, db):
    person = make.person("student", make.department())
    response = sign_in(client, google_token(person.email.upper()))
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["person"]["id"] == str(person.id)
    entry = last_entry(db, "auth.sign_in")
    assert entry.actor_id == person.id
    assert entry.after == {"method": "google"}


def test_student_sessions_last_longer_than_staff_sessions(client, make):
    student = make.person("student")
    staff = make.person("faculty")
    claims = {}
    for who in (student, staff):
        token = sign_in(client, google_token(who.email)).json()["token"]
        claims[who.kind] = jwt.decode(token, options={"verify_signature": False})
    settings = get_settings()
    assert claims["student"]["exp"] - claims["student"]["iat"] == settings.student_session_days * 86400
    assert claims["faculty"]["exp"] - claims["faculty"]["iat"] == settings.staff_session_hours * 3600
    # Only the person's id and session version travel in the token: roles are read on every request.
    assert set(claims["faculty"]) == {"iss", "aud", "sub", "sv", "iat", "exp"}


def test_a_kiet_account_not_on_the_list_is_refused_and_logged(client, db):
    response = sign_in(client, google_token("nobody.here@kiet.edu"))
    assert response.status_code == 403
    assert response.json()["code"] == "not_on_list"
    assert "not on the list" in response.json()["detail"]
    entry = last_entry(db, "auth.refused")
    assert entry.after == {"email": "nobody.here@kiet.edu", "reason": "not_on_list"}
    assert entry.actor_label == "google:nobody.here@kiet.edu"


@pytest.mark.parametrize(
    ("email", "overrides"),
    [
        ("someone@gmail.com", {"hd": None}),  # a personal Google account
        ("someone@kiet.edu", {"hd": None}),  # a personal Google account using a @kiet.edu address
        ("someone@kiet.edu", {"hd": "other.edu"}),
    ],
)
def test_accounts_outside_kiet_workspace_are_refused_and_logged(client, db, email, overrides):
    response = sign_in(client, google_token(email, **overrides))
    assert response.status_code == 403
    assert response.json()["code"] == "not_kiet"
    assert last_entry(db, "auth.refused").after == {"email": email, "reason": "not_kiet"}


def test_a_listed_outside_account_signs_in_only_if_it_is_a_person(client, make, db):
    # Not yet a person: refused like anyone not on the list, and logged.
    assert sign_in(client, google_token(EXTERNAL_EMAIL, hd=None)).json()["code"] == "not_on_list"
    person = make.person("faculty", email=EXTERNAL_EMAIL)
    make.role(person, "super_admin", "university")
    response = sign_in(client, google_token(EXTERNAL_EMAIL, hd=None))
    assert response.status_code == 200, response.text
    entry = last_entry(db, "auth.sign_in")
    assert entry.actor_id == person.id and entry.after == {"method": "google_external"}
    # Still needs a verified email, and the list is exact: another Gmail account is refused.
    assert sign_in(client, google_token(EXTERNAL_EMAIL, hd=None, email_verified=False)).status_code == 403
    assert sign_in(client, google_token("someone.else@gmail.com", hd=None)).json()["code"] == "not_kiet"


def test_a_listed_outside_account_can_never_self_register(client):
    response = client.post("/api/registration/start", json={"credential": google_token(EXTERNAL_EMAIL, hd=None)})
    assert response.status_code == 403 and response.json()["code"] == "not_kiet"


def test_an_unverified_email_is_refused(client, make):
    person = make.person()
    response = sign_in(client, google_token(person.email, email_verified=False))
    assert response.status_code == 403


@pytest.mark.parametrize("overrides", [{"aud": "someone-elses-client"}, {"exp": int(time.time()) - 600}, {"iss": "https://evil.example"}])
def test_bad_google_tokens_are_refused(client, make, overrides):
    person = make.person()
    assert sign_in(client, google_token(person.email, **overrides)).status_code == 401


def test_a_deactivated_person_cannot_sign_in(client, make):
    person = make.person(active=False)
    response = sign_in(client, google_token(person.email))
    assert response.status_code == 403
    assert response.json()["code"] == "inactive"


# ---------- Sessions ----------


def test_requests_without_a_valid_session_are_refused(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_forged_expired_and_foreign_audience_sessions_are_refused(client, make):
    person = make.person()
    now = int(time.time())
    base = {"iss": auth.SESSION_ISSUER, "aud": "web", "sub": str(person.id), "sv": 0, "iat": now, "exp": now + 60}
    secret = get_settings().session_secret
    for claims, key in [
        (base, "wrong-secret-wrong-secret-wrong-secret"),
        ({**base, "exp": now - 120}, secret),
        ({**base, "aud": "devconsole"}, secret),
        ({**base, "iss": "someone-else"}, secret),
    ]:
        token = jwt.encode(claims, key, algorithm="HS256")
        assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_raising_the_session_version_signs_the_person_out_everywhere(client, make):
    person = make.person()
    headers = bearer(person)
    assert client.get("/api/me", headers=headers).status_code == 200
    stored = make.session.get(Person, person.id)
    stored.session_version += 1
    make.session.commit()
    response = client.get("/api/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["code"] == "session_expired"


def test_deactivating_a_person_ends_their_sessions(client, make):
    person = make.person()
    headers = bearer(person)
    stored = make.session.get(Person, person.id)
    stored.active = False
    make.session.commit()
    assert client.get("/api/me", headers=headers).status_code == 401


def test_refresh_gives_a_new_token_and_logout_is_logged(client, make, db):
    person = make.person()
    response = client.post("/api/auth/refresh", headers=bearer(person))
    assert response.status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {response.json()['token']}"}).status_code == 200
    other_device = bearer(person)
    assert client.post("/api/auth/logout", headers=bearer(person)).status_code == 204
    assert last_entry(db, "auth.sign_out").actor_id == person.id
    # Signing out ends every session, so a token left on another machine stops working.
    assert client.get("/api/me", headers=other_device).status_code == 401


def test_a_revoked_role_stops_working_at_once(client, make):
    department = make.department()
    admin = make.person("faculty", department)
    grant = make.role(admin, "dept_admin", "department", department.id)
    headers = bearer(admin)
    assert client.get("/api/people", headers=headers).status_code == 200
    from datetime import UTC, datetime

    grant = make.session.merge(grant)
    grant.revoked_at = datetime.now(UTC)
    grant.revoke_reason = "Moved to another post."
    make.session.commit()
    assert client.get("/api/people", headers=headers).status_code == 403


# ---------- Me and consent ----------


def test_me_shows_profile_roles_and_that_consent_is_needed(client, make):
    department = make.department()
    section = make.section(department)
    student = make.person("student", department, section)
    body = client.get("/api/me", headers=bearer(student)).json()
    assert body["person"]["department"] == department.code
    assert body["person"]["section"] == section.name
    # Your own contact details are always yours to see.
    assert body["person"]["email"] == student.email
    assert body["person"]["roles"] == []
    assert body["consent"]["required"] is True
    assert body["consent"]["text"]


def test_accepting_consent_records_the_version_and_is_logged(client, make, db):
    person = make.person()
    headers = bearer(person)
    version = client.get("/api/me", headers=headers).json()["consent"]["version"]
    assert client.post("/api/me/consent", headers=headers, json={"version": "an-old-version"}).status_code == 409
    assert client.post("/api/me/consent", headers=headers, json={"version": version}).status_code == 204
    consent = client.get("/api/me", headers=headers).json()["consent"]
    assert consent["required"] is False
    assert consent["accepted_at"] is not None
    assert last_entry(db, "me.consent").after == {"consent_version": version}


def test_development_sign_in_does_not_exist_unless_enabled(client):
    # DEV_SIGN_IN is false in tests, as everywhere but a developer's machine.
    assert client.post("/api/dev/sign-in", json={"email": "a@kiet.edu"}).status_code == 404
    assert client.get("/api/dev/people").status_code == 404
