"""Rate limits shared by every API worker, stored in PostgreSQL (fixed windows; architecture §2).

Each window is its own row (key, window_start), so counting is one upsert and old windows are removed by the cleanup
job. Counted in a separate transaction, so an attempt still counts when the request itself fails and rolls back, which
is the whole point for refused sign-ins.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.dialects.postgresql import insert

from ..db import get_engine
from ..errors import ApiError
from ..models import RateLimit


def window_start(now: datetime, window: timedelta) -> datetime:
    seconds = int(window.total_seconds())
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, UTC)


def hit(key: str, limit: int, window: timedelta, message: str) -> None:
    """Counts one attempt for `key`; raises 429 once more than `limit` attempts fall in the current window."""
    start = window_start(datetime.now(UTC), window)
    statement = (
        insert(RateLimit)
        .values(key=key, window_start=start, count=1)
        .on_conflict_do_update(index_elements=[RateLimit.key, RateLimit.window_start], set_={"count": RateLimit.count + 1})
        .returning(RateLimit.count)
    )
    with get_engine().begin() as connection:
        count = connection.execute(statement).scalar_one()
    if count > limit:
        raise ApiError(message, 429)
