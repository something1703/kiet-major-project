"""Geocam (Phase 4 step 5): the photo that proves a presentation took place, where and when.

The original is kept as uploaded; a worker job makes the stamped copy (a bar with team, room, phase, IST time,
coordinates and who took it), re-encoded so no EXIF metadata survives. Flags are for review and never block marks:
outside_fence (farther than the room's geofence radius, or the campus default), low_accuracy (> 100 m), no_location,
clock_skew (the phone's clock more than 5 minutes off the server's).
"""

import io
import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..errors import ApiError
from ..ids import uuid7
from ..models import File, Geofence, GeoSnapshot, Panel, PanelSlot, Person, Phase, Room, Team
from ..permissions import Principal
from . import audit, files, jobs, marking, teams
from .marking import marking_target

IST = ZoneInfo("Asia/Kolkata")
MAX_BYTES = 10 * 1024 * 1024
LOW_ACCURACY_M = 100
CLOCK_SKEW = timedelta(minutes=5)


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Haversine distance in metres."""
    radius = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def _fence(db: Session, panel: Panel | None) -> tuple[float, float, int] | None:
    if panel and panel.room_id:
        room = db.get(Room, panel.room_id)
        fence = db.get(Geofence, room.geofence_id) if room and room.geofence_id else None
        if fence and fence.active:
            return float(fence.lat), float(fence.lng), fence.radius_m
    settings = get_settings()
    if settings.geofence_default_lat is not None and settings.geofence_default_lng is not None:
        return settings.geofence_default_lat, settings.geofence_default_lng, settings.geofence_default_radius_m
    return None


def capture(
    db: Session,
    principal: Principal,
    *,
    phase_id: uuid.UUID,
    team_id: uuid.UUID,
    data: bytes,
    lat: float | None,
    lng: float | None,
    accuracy_m: float | None,
    client_time: datetime | None,
) -> GeoSnapshot:
    # Judges reach teams through their panels (the permission below), not the team lists: load the team directly.
    phase, team = marking.load(db, phase_id, team_id)
    grant = permissions.require(principal, "geocam.capture", marking_target(db, phase, team), entity=str(team.id))
    if phase.state != "open":
        raise ApiError("Photos are taken while the phase is open.", 409, code="phase_not_open")
    if len(data) > MAX_BYTES or not data:
        raise ApiError("The photo must be under 10 MB.", 413)
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):
        raise ApiError("Take the photo again: it must be a JPEG or PNG.", 422, code="type")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except Exception as exc:  # Pillow raises many kinds for broken images
        raise ApiError("The photo could not be read. Take it again.", 422, code="type") from exc
    now = datetime.now(UTC)
    panel = db.scalar(
        select(Panel).join(PanelSlot, PanelSlot.panel_id == Panel.id).where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
    )
    flags: list[str] = []
    distance = inside = None
    if lat is None or lng is None:
        flags.append("no_location")
    else:
        fence = _fence(db, panel)
        if fence:
            distance = distance_m(lat, lng, fence[0], fence[1])
            inside = distance <= fence[2]
            if not inside:
                flags.append("outside_fence")
        if accuracy_m is not None and accuracy_m > LOW_ACCURACY_M:
            flags.append("low_accuracy")
    if client_time is not None and abs(client_time - now) > CLOCK_SKEW:
        flags.append("clock_skew")
    original = files.store(
        db, principal.person_id, f"{team.code}-{phase.code}.jpg", "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png", data
    )
    snapshot = GeoSnapshot(
        id=uuid7(),
        team_id=team.id,
        phase_id=phase.id,
        panel_id=panel.id if panel else None,
        taken_by=principal.person_id,
        client_time=client_time,
        lat=Decimal(str(round(lat, 6))) if lat is not None else None,
        lng=Decimal(str(round(lng, 6))) if lng is not None else None,
        accuracy_m=Decimal(str(round(accuracy_m, 1))) if accuracy_m is not None else None,
        distance_m=Decimal(str(round(distance, 1))) if distance is not None else None,
        inside=inside,
        original_file_id=original.id,
        flags=flags,
    )
    db.add(snapshot)
    db.flush()
    jobs.enqueue(db, "snapshot.stamp", {"snapshot_id": str(snapshot.id)}, dedupe_key=f"snapshot.stamp:{snapshot.id}")
    audit.record(
        db,
        principal.audit_actor(grant),
        "geocam.capture",
        "geo_snapshot",
        snapshot.id,
        after={"phase": phase.code, "flags": flags, "distance_m": snapshot.distance_m},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return snapshot


def stamp(db: Session, payload: dict[str, Any]) -> None:
    """Worker job: the stamped copy, re-encoded (no EXIF), at most 1600 px wide."""
    snapshot = db.get(GeoSnapshot, uuid.UUID(payload["snapshot_id"]), with_for_update=True)
    if snapshot is None or snapshot.stamped_file_id is not None:
        return
    original = db.get(File, snapshot.original_file_id)
    team = db.get(Team, snapshot.team_id)
    phase = db.get(Phase, snapshot.phase_id)
    taker = db.scalar(select(Person.name).where(Person.id == snapshot.taken_by))
    panel = db.get(Panel, snapshot.panel_id) if snapshot.panel_id else None
    room = db.get(Room, panel.room_id) if panel and panel.room_id else None
    with Image.open(io.BytesIO(files.read(original))) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    image.thumbnail((1600, 1600))
    bar = max(48, image.height // 12)
    canvas = Image.new("RGB", (image.width, image.height + bar), (0, 48, 76))
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    where = f"{snapshot.lat}, {snapshot.lng} ±{snapshot.accuracy_m} m" if snapshot.lat is not None else "no location"
    lines = [
        f"{team.code} · {phase.name} · {room.building + ' ' + room.name if room else 'room not set'}",
        f"{snapshot.server_time.astimezone(IST):%d %b %Y %I:%M %p} IST · {where} · {taker}",
    ]
    for index, line in enumerate(lines):
        draw.text((12, image.height + 6 + index * (bar // 2 - 2)), line, fill=(255, 255, 255))
    buffer = io.BytesIO()
    canvas.save(buffer, "JPEG", quality=85)
    stamped = files.store(db, snapshot.taken_by, f"{team.code}-{phase.code}-stamped.jpg", "image/jpeg", buffer.getvalue())
    snapshot.stamped_file_id = stamped.id
    db.flush()


def for_team(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID) -> list[dict[str, Any]]:
    team = teams.get_visible(db, principal, team_id)
    if principal.kind != "student":
        teams.require(db, principal, "teams.view", team)
    rows = db.execute(
        select(GeoSnapshot, Person.name)
        .join(Person, Person.id == GeoSnapshot.taken_by)
        .where(GeoSnapshot.team_id == team.id, GeoSnapshot.phase_id == phase_id)
        .order_by(GeoSnapshot.server_time.desc())
    ).all()
    return [
        {
            "id": s.id,
            "taken_by": name,
            "server_time": s.server_time,
            "distance_m": s.distance_m,
            "inside": s.inside,
            "flags": s.flags,
            "file_id": s.stamped_file_id or s.original_file_id,
        }
        for s, name in rows
    ]
