from unittest.mock import patch

from sqlalchemy.exc import OperationalError

from app.routers import health


def test_health_reports_ok_when_database_is_at_head(client):
    response = client.get("/api/health")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["migrations"] == "at head"
    assert body["version"] == "test"
    assert 0 <= body["disk_free_percent"] <= 100


def test_health_fails_when_database_is_unreachable(client):
    def unreachable():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    with patch.object(health, "get_engine", return_value=type("E", (), {"connect": staticmethod(unreachable)})()):
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"


def test_health_fails_when_the_database_is_behind_the_code(client):
    # This image would have a migration "9999" the database lacks.
    with patch.object(health, "expected_heads", return_value=frozenset({"9999"})):
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["migrations"] == "behind"


def test_health_is_ok_when_the_database_is_ahead_of_the_code(client):
    # The old colour during a release, or after a rollback: the database has a newer (additive) migration.
    with patch.object(health, "database_state", return_value=(True, frozenset({"0099"}))):
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["migrations"] == "ahead"


def test_responses_carry_security_headers(client):
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"
