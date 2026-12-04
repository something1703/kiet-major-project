"""The release freeze (deployment §5.4, §5.5): while it is on, `kpp update` does not release to production and the reboot
window does not reboot. Set with `kpp freeze on --reason ...` (and, later, by super admins in the app); stored in
app_setting "release.freeze" so the server tool and the app read the same switch; every change is in the activity log.
Phase 4 adds: on automatically while an assessment phase is open.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import AppSetting
from . import audit

KEY = "release.freeze"


def current(db: Session) -> dict[str, Any] | None:
    """The freeze if it is on ({reason, by, at}), else None."""
    setting = db.get(AppSetting, KEY)
    value = setting.value if setting else None
    return value if isinstance(value, dict) and value.get("on") else None


def set_freeze(db: Session, actor: audit.Actor, on: bool, reason: str) -> dict[str, Any]:
    if len(reason.strip()) < 10:
        raise ApiError("Give a reason of at least 10 characters.", 422)
    before = current(db)
    value = {"on": on, "reason": reason.strip(), "by": actor.label, "at": datetime.now(UTC).isoformat()}
    setting = db.get(AppSetting, KEY, with_for_update=True)
    if setting is None:
        db.add(AppSetting(key=KEY, value=value, updated_by=actor.person_id))
    else:
        setting.value = value
        setting.updated_by = actor.person_id
    db.flush()
    audit.record(
        db, actor, "release.freeze" if on else "release.unfreeze", "app_setting", KEY, before=before, after=value, reason=reason.strip()
    )
    db.commit()
    return value
