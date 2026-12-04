"""The activity log: append-only for everyone, hash-chained by the database, verifiable (Phase 1 step 6 tests)."""

import threading
import uuid
from collections.abc import Iterator

import psycopg.errors
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app import request_context
from app.db import get_sessionmaker
from app.models import AuditLog
from app.services import audit
from conftest import rebuild_schema

GENESIS = "0" * 64


def write(n: int = 1, **kwargs) -> list[AuditLog]:
    """Commits n entries as kpp_app and returns them."""
    with get_sessionmaker()() as session:
        entries = [audit.record(session, audit.SYSTEM, "test.write", "test", uuid.uuid4(), **kwargs) for _ in range(n)]
        session.commit()
        return entries


def verify():
    with get_sessionmaker()() as session:
        return audit.verify(session)


def test_record_builds_a_chain_in_the_database():
    first, second = write(2, after={"title": "Smart irrigation"})
    assert len(first.hash) == 64
    assert second.prev_hash == first.hash
    assert second.id > first.id
    assert first.at is not None
    assert verify().ok


def test_first_entry_links_to_the_genesis_hash(db):
    first = db.execute(text("SELECT prev_hash FROM audit_log ORDER BY id LIMIT 1")).scalar()
    if first is None:
        write()
        first = db.execute(text("SELECT prev_hash FROM audit_log ORDER BY id LIMIT 1")).scalar()
    assert first == GENESIS


def test_writers_cannot_choose_hash_time_or_id(db):
    db.execute(
        text(
            "INSERT INTO audit_log (actor_label, action, entity_type, at, prev_hash, hash) "
            "VALUES ('x', 'test.forge', 'test', '2000-01-01', repeat('a', 64), repeat('b', 64))"
        )
    )
    row = db.execute(text("SELECT at, prev_hash, hash FROM audit_log WHERE action = 'test.forge'")).one()
    assert row.hash != "b" * 64
    assert row.prev_hash != "a" * 64
    assert row.at.year >= 2026
    db.rollback()
    chosen = db.execute(
        text("INSERT INTO audit_log (id, actor_label, action, entity_type) VALUES (1, 'x', 'test.forge', 'test') RETURNING id")
    ).scalar_one()
    assert chosen != 1
    db.rollback()


def test_each_entry_uses_exactly_one_id():
    first, second, third = write(3)
    assert (second.id - first.id, third.id - second.id) == (1, 1)


def test_only_changed_fields_are_kept():
    before, after = audit.changed_fields({"title": "Old", "mentor": "A"}, {"title": "New", "mentor": "A"})
    assert before == {"title": "Old"}
    assert after == {"title": "New"}


def test_values_that_json_cannot_hold_are_stored_as_text():
    marker = uuid.uuid4()
    (entry,) = write(after={"person": marker, "value": 12.5})
    assert entry.after == {"person": str(marker), "value": 12.5}
    assert verify().ok


def test_request_id_and_ip_come_from_the_request_context():
    tokens = request_context.request_id.set("req-123"), request_context.client_ip.set("203.0.113.9")
    try:
        (entry,) = write()
    finally:
        request_context.request_id.reset(tokens[0])
        request_context.client_ip.reset(tokens[1])
    assert entry.request_id == "req-123"
    assert entry.ip == "203.0.113.9"


def test_rolled_back_change_leaves_no_entry_and_a_valid_chain():
    with get_sessionmaker()() as session:
        entry = audit.record(session, audit.SYSTEM, "test.rollback", "test")
        assert entry.id is not None
        session.rollback()
    with get_sessionmaker()() as session:
        assert session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'test.rollback'")).scalar() == 0
    write()
    assert verify().ok


def test_concurrent_writers_keep_one_unbroken_chain():
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for _ in range(5):
                write()
        except BaseException as exc:  # reported below, so a failing thread fails the test
            errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    result = verify()
    assert result.ok, result.problem


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit_log SET reason = 'edited'", "DELETE FROM audit_log", "TRUNCATE audit_log"],
)
def test_app_role_cannot_change_or_remove_entries(db, statement):
    write()
    with pytest.raises(DBAPIError) as error:
        db.execute(text(statement))
    assert isinstance(error.value.orig, psycopg.errors.InsufficientPrivilege)


@pytest.mark.parametrize("table", ["audit_log", "log_anchor"])
@pytest.mark.parametrize("statement", ["UPDATE {table} SET last_id = 0", "DELETE FROM {table}", "TRUNCATE {table}"])
def test_even_the_owner_cannot_change_or_remove_entries(owner_engine: Engine, table, statement):
    (entry,) = write()
    if table == "audit_log":
        statement = statement.replace("last_id = 0", "reason = 'edited'")
    else:
        # Row triggers only fire for rows that exist. A true anchor, so later verifications still pass; a date of its own.
        with owner_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO log_anchor (date, last_id, last_hash, sent_to) "
                    "VALUES (date '2000-01-01' + (SELECT count(*)::int FROM log_anchor), :id, :hash, 'test')"
                ),
                {"id": entry.id, "hash": entry.hash},
            )
    with owner_engine.connect() as connection, pytest.raises(DBAPIError) as error:
        connection.execute(text(statement.format(table=table)))
    assert "append-only" in str(error.value.orig)


# Tampering. These tests act as an attacker with superuser rights, who can switch the protection off: the chain and the
# anchors are what catch them. They break the chain on purpose, so the schema is rebuilt afterwards.


@pytest.fixture
def attacker(owner_engine: Engine) -> Iterator:
    def run(statement: str) -> None:
        with owner_engine.begin() as connection:
            connection.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_immutable"))
            connection.execute(text(statement))
            connection.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_immutable"))

    yield run
    rebuild_schema(owner_engine)


def test_an_edited_entry_is_detected(attacker):
    _, middle, _ = write(3)
    attacker(f"UPDATE audit_log SET reason = 'quietly changed' WHERE id = {middle.id}")
    result = verify()
    assert not result.ok
    assert result.problem == f"Entry {middle.id} was changed after it was written."


def test_a_removed_entry_is_detected(attacker):
    _, middle, last = write(3)
    attacker(f"DELETE FROM audit_log WHERE id = {middle.id}")
    result = verify()
    assert not result.ok
    assert result.problem == f"Entry {last.id} does not follow the entry before it (an entry was removed)."


def test_entries_removed_from_the_end_are_caught_by_the_anchor(attacker, owner_engine):
    (last,) = write()
    with owner_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO log_anchor (date, last_id, last_hash, sent_to) VALUES (current_date, :id, :hash, 'test')"),
            {"id": last.id, "hash": last.hash},
        )
    assert verify().ok
    attacker(f"DELETE FROM audit_log WHERE id = {last.id}")
    result = verify()
    assert not result.ok
    assert "is missing" in (result.problem or "")
