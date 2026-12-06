"""Access-control sweep (Phase 5 step 5): a student asks for every team-scoped page of a team they are not in."""

import uuid

import pytest

from conftest import bearer
from test_mentoring import build_team

TEAM_PATHS = [
    "/api/teams/{team}",
    "/api/teams/{team}/preferences",
    "/api/teams/{team}/changes",
    "/api/teams/{team}/proposal",
    "/api/teams/{team}/progress",
    "/api/teams/{team}/progress.xlsx",
    "/api/teams/{team}/notes",
    "/api/teams/{team}/submissions",
    "/api/teams/{team}/timeline",
    "/api/teams/{team}/outcomes",
    "/api/phases/{phase}/teams/{team}/sheet",
    "/api/phases/{phase}/teams/{team}/results",
    "/api/phases/{phase}/teams/{team}/snapshots",
]


def _phase(client, world) -> str:
    phases = client.get(f"/api/programme-runs/{world['run'].id}/phases", headers=bearer(world["coordinator"])).json()
    return phases[0]["id"] if phases else str(uuid.uuid4())


@pytest.mark.parametrize("path", TEAM_PATHS)
def test_a_student_cannot_open_another_teams_pages(client, make, path):
    world = build_team(client, make)
    url = path.format(team=world["team"]["id"], phase=_phase(client, world))
    outsider = world["students"][3]
    other_department = make.person("student", make.department(), make.section(year=2023))
    for person in (outsider, other_department):
        response = client.get(url, headers=bearer(person))
        assert response.status_code in (403, 404), f"{path} gave {response.status_code} to a student outside the team"


def test_the_sweep_is_not_vacuous_members_get_in(client, make):
    world = build_team(client, make)
    member = world["students"][0]
    for path in ("/api/teams/{team}", "/api/teams/{team}/progress", "/api/teams/{team}/timeline"):
        assert client.get(path.format(team=world["team"]["id"]), headers=bearer(member)).status_code == 200, path
