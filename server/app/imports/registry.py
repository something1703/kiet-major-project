"""Every import kind, by name: the people kinds of Phase 1 and the ones later phases add."""

from . import bank, teams
from .kinds import KINDS as PEOPLE_KINDS
from .kinds import Kind

KINDS: dict[str, Kind] = {
    **PEOPLE_KINDS,
    "bank": Kind("bank", "Project Bank", "Project Bank", bank.COLUMNS, bank.INSTRUCTIONS, bank.plan_bank, action="bank.review"),
    "teams": Kind("teams", "Teams", "Teams", teams.COLUMNS, teams.INSTRUCTIONS, teams.plan_teams, action="teams.edit"),
}
