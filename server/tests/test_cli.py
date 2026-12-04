"""Server commands used by `kpp` (deployment §5.4): freeze, release record, admin-add, verify-log."""

import uuid

from sqlalchemy import select

from app import cli
from app.db import get_sessionmaker
from app.models import AuditLog, Person, RoleAssignment


def last(action: str) -> AuditLog:
    with get_sessionmaker()() as db:
        return db.scalar(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc()))


def test_freeze_on_blocks_status_and_off_allows_it_and_both_are_logged(capsys):
    assert cli.main(["freeze", "on", "--reason", "Sem 7 presentations this week", "--by", "kppadmin"]) == 0
    assert cli.main(["freeze", "status"]) == cli.FROZEN
    assert "Sem 7 presentations" in capsys.readouterr().out
    assert last("release.freeze").reason == "Sem 7 presentations this week"
    assert last("release.freeze").actor_label == "kppadmin"
    assert cli.main(["freeze", "off", "--reason", "Presentations are over"]) == 0
    assert cli.main(["freeze", "status"]) == 0
    assert last("release.unfreeze").before["reason"] == "Sem 7 presentations this week"


def test_freeze_needs_a_reason():
    assert cli.main(["freeze", "on"]) == 2


def test_a_release_is_recorded():
    assert cli.main(["record-release", "--version", "1.2.3", "--digest", "sha256:abc", "--channel", "prod"]) == 0
    assert last("release.deployed").after == {"version": "1.2.3", "digest": "sha256:abc", "channel": "prod"}


def test_admin_add_creates_the_first_super_admin_once(capsys):
    email = f"first.admin.{uuid.uuid4().hex[:6]}@kiet.edu"
    assert cli.main(["admin-add", "--email", email, "--role", "super_admin"]) == 2  # not imported yet, no --name
    assert cli.main(["admin-add", "--email", email, "--role", "super_admin", "--name", "Dr. First Admin"]) == 0
    assert cli.main(["admin-add", "--email", email, "--role", "super_admin"]) == 0
    assert "already" in capsys.readouterr().out
    with get_sessionmaker()() as db:
        person = db.scalar(select(Person).where(Person.email == email))
        roles = list(db.scalars(select(RoleAssignment.role).where(RoleAssignment.person_id == person.id)))
    assert roles == ["super_admin"]
    assert cli.main(["admin-add", "--email", email, "--role", "dean"]) == 2  # only university roles here


def test_verify_log_passes_on_an_intact_log(capsys):
    assert cli.main(["verify-log"]) == 0
    assert "Activity log verified" in capsys.readouterr().out
