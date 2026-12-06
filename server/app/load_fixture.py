"""
Load-test data (Phase 5 step 4): `python -m app.load_fixture --api http://127.0.0.1:8000 --out /tmp/load.json`.

Builds one fake department sized for the k6 scenarios in `load/`, then writes the ids and session tokens k6 needs.
Runs only when ENVIRONMENT is development or staging, never production. Everything is generated: names like
"Load Student 0042", @kiet.edu addresses that do not exist, phones starting +910000.

People, the batch, the run, the bank entry and the upload slot are inserted directly (one `load.fixture` log entry).
Everything with rules attached (teams, allocation, phases, rubrics, panels, judges, opening, publishing) goes through the
running API, so the same checks and activity-log entries run as in real use. Tokens are minted here, only for people this
run created, and the output file holds them: keep it out of git (load/*.json is ignored) and delete it afterwards.

Scenarios it prepares (deployment targets in 05-phase-5 step 4):
  results  students of a published phase open their results (marks are not filled in: they show as awaiting marks)
  marking  judges, each with a team and its sheet (criteria and students) in an open phase
  uploads  one student per team with an open file slot
  people   a super admin and a department of `--people` people for admin lists
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import insert
from sqlalchemy.orm import Session

from .auth import issue_session
from .config import get_settings
from .db import get_sessionmaker
from .ids import uuid7
from .models import BankEntry, Batch, Department, Person, Phase, ProgrammeRun, RoleAssignment, Section, SubmissionSlot
from .services import audit

TEAM_SIZE = 4
SECTION_SIZE = 60
JUDGES_PER_PANEL = 3


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def call(self, method: str, path: str, token: str, body: Any = None) -> Any:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(  # noqa: S310 - the operator gives the API address
            f"{self.base}{path}",
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                raw = response.read()
        except urllib.error.HTTPError as error:
            raise SystemExit(f"{method} {path} failed with {error.code}: {error.read().decode()[:500]}") from error
        return json.loads(raw) if raw else None


def _people(db: Session, department: Department, kind: str, count: int, start: int, **values: Any) -> list[uuid.UUID]:
    rows = []
    for n in range(start, start + count):
        number = f"{department.code.lower()}{kind[0]}{n:05d}"
        rows.append(
            {
                "id": uuid7(),
                "kind": kind,
                "name": f"Load {kind.title()} {n:05d}",
                "email": f"{number}@kiet.edu",
                "phone": f"+910000{n % 1000000:06d}",
                "department_id": department.id,
                "roll_no" if kind == "student" else "employee_no": number,
                **values,
            }
        )
    if rows:
        db.execute(insert(Person), rows)
    return [row["id"] for row in rows]


def _role(db: Session, person_id: uuid.UUID, role: str, scope_type: str, scope_id: object | None, programme: str | None = None) -> None:
    db.add(
        RoleAssignment(
            id=uuid7(),
            person_id=person_id,
            role=role,
            scope_type=scope_type,
            scope_id=None if scope_id is None else str(scope_id),
            programme=programme,
        )
    )


def build(db: Session, api: Api, students: int, judges: int, people: int) -> dict[str, Any]:
    settings = get_settings()
    code = f"L{uuid.uuid4().hex[:7].upper()}"
    department = Department(code=code, name=f"Load test {code}")
    db.add(department)
    db.flush()
    batch = Batch(id=uuid7(), department_id=department.id, admission_year=2023, name=f"{code} 2023")
    db.add(batch)
    db.flush()
    student_ids: list[uuid.UUID] = []
    for s in range(0, students, SECTION_SIZE):
        section = Section(id=uuid7(), batch_id=batch.id, name=f"S{s // SECTION_SIZE + 1}")
        db.add(section)
        db.flush()
        student_ids += _people(db, department, "student", min(SECTION_SIZE, students - s), s, batch_id=batch.id, section_id=section.id)
    teams_wanted = len(student_ids) // TEAM_SIZE
    supervisors = _people(db, department, "faculty", max(1, teams_wanted // 4), 0)
    judge_ids = _people(db, department, "faculty", judges, len(supervisors))
    staff = _people(db, department, "faculty", 3, len(supervisors) + judges)
    admin, coordinator, dept_admin = staff
    _role(db, admin, "super_admin", "university", None)
    _role(db, coordinator, "project_coordinator", "department", department.id, "major")
    _role(db, dept_admin, "dept_admin", "department", department.id)
    filler = max(0, people - len(student_ids) - len(supervisors) - judges - 3)
    _people(db, department, "faculty", filler, len(supervisors) + judges + 3)
    run = ProgrammeRun(
        id=uuid7(),
        programme="major",
        batch_id=batch.id,
        name=f"Load Major {code}",
        team_min=3,
        team_max=TEAM_SIZE,
        team_preferred=TEAM_SIZE,
        penalty_project_on=True,
        penalty_members_on=False,
        status="active",
    )
    db.add(run)
    entry = BankEntry(
        id=uuid7(),
        code=f"BANK-{code}-LOAD",
        programme="major",
        title=f"Load test project {code}",
        department_id=department.id,
        source="faculty",
        category="research",
        problem_statement="Generated for load testing.",
        domain="Load testing",
        required_skills=[],
        expert_faculty=[],
        interdisciplinary=False,
        participating_departments=[],
        sdgs=[9],
        sdg_not_applicable=False,
        expected_outcomes=["research.publication"],
        status="approved",
        max_teams=teams_wanted + 1,
    )
    db.add(entry)
    db.flush()
    audit.record(
        db,
        audit.SYSTEM,
        "load.fixture",
        "department",
        department.id,
        after={"students": len(student_ids), "judges": judges, "people": people},
        department_id=department.id,
    )
    db.commit()

    def token(person_id: uuid.UUID) -> str:
        person = db.get(Person, person_id)
        return issue_session(person, settings)["token"]

    as_coordinator, as_admin, as_dept_admin = token(coordinator), token(admin), token(dept_admin)

    print(f"Department {code}: forming {teams_wanted} teams", file=sys.stderr)
    teams: list[dict[str, Any]] = []
    for t in range(teams_wanted):
        members = student_ids[t * TEAM_SIZE : (t + 1) * TEAM_SIZE]
        created = api.call("POST", "/api/teams", as_coordinator, {"programme_run_id": str(run.id), "members": [str(m) for m in members]})
        api.call(
            "POST",
            f"/api/teams/{created['id']}/allocate",
            as_coordinator,
            {"bank_entry_id": str(entry.id), "supervisor_id": str(supervisors[t // 4 % len(supervisors)])},
        )
        teams.append({"id": created["id"], "members": [str(m) for m in members]})

    # A published phase for the results scenario.
    published = api.call("POST", f"/api/programme-runs/{run.id}/phases", as_admin, {"code": "major_s5"})
    api.call("POST", f"/api/phases/{published['id']}/rubric", as_admin)
    api.call("POST", f"/api/phases/{published['id']}/state", as_dept_admin, {"action": "open"})
    api.call("POST", f"/api/phases/{published['id']}/state", as_dept_admin, {"action": "close"})
    api.call("POST", f"/api/phases/{published['id']}/publish", as_admin, {"confirm": published["name"]})

    # An open phase with panels for the marking scenario: three judges a panel, teams shared out.
    print(f"Planning {judges // JUDGES_PER_PANEL} panels", file=sys.stderr)
    marking = api.call("POST", f"/api/programme-runs/{run.id}/phases", as_admin, {"code": "major_s6"})
    api.call("POST", f"/api/phases/{marking['id']}/rubric", as_admin)
    panel_count = max(1, judges // JUDGES_PER_PANEL)
    judge_work: list[dict[str, Any]] = []
    for p in range(panel_count):
        name = f"Load panel {p + 1:03d}"
        plan = api.call("POST", f"/api/phases/{marking['id']}/panels", as_coordinator, {"name": name})
        panel_id = next(panel["id"] for panel in plan["panels"] if panel["name"] == name)
        panel_judges = judge_ids[p * JUDGES_PER_PANEL : (p + 1) * JUDGES_PER_PANEL]
        for judge in panel_judges:
            api.call("POST", f"/api/panels/{panel_id}/judges", as_coordinator, {"person_id": str(judge)})
        panel_teams = teams[p::panel_count]
        api.call("PUT", f"/api/panels/{panel_id}/slots", as_coordinator, {"slots": [{"team_id": team["id"]} for team in panel_teams]})
        for i, judge in enumerate(panel_judges):
            if panel_teams:
                judge_work.append({"person_id": judge, "team_id": panel_teams[i % len(panel_teams)]["id"]})
    api.call("POST", f"/api/phases/{marking['id']}/state", as_dept_admin, {"action": "open"})
    print(f"Reading {len(judge_work)} judges' sheets", file=sys.stderr)
    judge_out = []
    for work in judge_work:
        as_judge = token(work["person_id"])
        sheet = api.call("GET", f"/api/phases/{marking['id']}/teams/{work['team_id']}/sheet", as_judge)
        criteria = [
            {"id": criterion["id"], "max": float(criterion["max_marks"])}
            for component in sheet["components"]
            for criterion in component["criteria"]
        ]
        judge_out.append(
            {
                "token": as_judge,
                "team_id": work["team_id"],
                "criteria": criteria,
                "students": [student["id"] for student in sheet["students"]],
            }
        )

    # An open file slot for the uploads scenario.
    phase = db.get(Phase, uuid.UUID(marking["id"]))
    slot = SubmissionSlot(
        id=uuid7(),
        phase_id=phase.id,
        kind="report",
        title="Load test report",
        accepts="file",
        allowed_types=["pdf"],
        due_at=datetime.now(UTC) + timedelta(days=30),
    )
    db.add(slot)
    db.commit()

    return {
        "department": code,
        "department_id": department.id,
        "results": [{"token": token(uuid.UUID(member))} for team in teams for member in team["members"]],
        "marking": {"phase_id": marking["id"], "judges": judge_out},
        "uploads": {
            "slot_id": str(slot.id),
            "students": [{"token": token(uuid.UUID(team["members"][0])), "team_id": team["id"]} for team in teams],
        },
        "people": {"token": as_admin, "department_id": department.id},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.load_fixture", description="Build fake data and tokens for the k6 load tests.")
    parser.add_argument("--api", required=True, help="the running API, e.g. http://127.0.0.1:8000")
    parser.add_argument("--out", required=True, help="where to write the ids and tokens (JSON)")
    parser.add_argument("--students", type=int, default=2000)
    parser.add_argument("--judges", type=int, default=300)
    parser.add_argument("--people", type=int, default=10000, help="people in the department in all (for admin lists)")
    args = parser.parse_args(argv)
    if get_settings().environment not in ("development", "staging"):
        print("Load data is only built on development or staging, never production.", file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        data = build(db, Api(args.api), args.students, args.judges, args.people)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    print(
        f"Wrote {args.out}: {len(data['results'])} students, {len(data['marking']['judges'])} judges, "
        f"{len(data['uploads']['students'])} uploaders. It holds session tokens: delete it after the run.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
