"""Feedback (Phase 5 step 2): anyone gives it once per phase; only super admins read it."""

from conftest import bearer


def test_feedback_is_given_once_and_read_by_super_admins(client, make):
    student = make.person("student", make.department())
    teacher = make.person("faculty")
    admin = make.super_admin()
    body = {"role": "student", "rating": 4, "worked": "Clear marks and remarks.", "improve": "Earlier reminders."}
    assert client.post("/api/feedback", json=body, headers=bearer(student)).status_code == 201
    assert client.post("/api/feedback", json={**body, "role": "mentor", "rating": 6}, headers=bearer(teacher)).status_code == 422
    assert client.post("/api/feedback", json={**body, "role": "mentor"}, headers=bearer(teacher)).status_code == 201
    assert client.get("/api/feedback", headers=bearer(student)).status_code == 403
    listed = client.get("/api/feedback", params={"role": "student"}, headers=bearer(admin)).json()
    assert listed["count"] >= 1 and all(item["role"] == "student" for item in listed["items"])
    assert client.get("/api/feedback/export.xlsx", headers=bearer(admin)).content[:2] == b"PK"
