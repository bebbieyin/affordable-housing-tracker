"""Normalize source-backed values without filling gaps with inferred project data."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from persistence import ProjectObservation

ApplicationStatus = Literal["open", "closed", "upcoming", "unknown"]
MALAYSIA_TIME = ZoneInfo("Asia/Kuala_Lumpur")


def resolve_status(
    *,
    explicit_status: ApplicationStatus,
    application_start: date | None,
    application_end: date | None,
    observed_at: datetime,
) -> ApplicationStatus:
    """Use verified status or a complete official application-date window."""
    if explicit_status != "unknown":
        return explicit_status
    if application_start is None or application_end is None:
        return "unknown"
    if application_start > application_end:
        return "unknown"
    today = observed_at.astimezone(MALAYSIA_TIME).date()
    if today < application_start:
        return "upcoming"
    if today > application_end:
        return "closed"
    return "open"


def optional_text(value: str | None) -> str | None:
    """Keep absent or blank area text unknown and collapse layout whitespace."""
    if value is None:
        return None
    return " ".join(value.split()) or None


def normalize_observation(observation: ProjectObservation) -> ProjectObservation:
    """Prepare a successful observation for UTC and SQL numeric precision."""
    name = " ".join(observation.name.split())
    source_url = observation.source_url.strip()
    if not name or not source_url:
        message = "A successful observation needs a project name and source URL"
        raise ValueError(message)
    if observation.observed_at.tzinfo is None:
        message = "Observation timestamp must be timezone-aware"
        raise ValueError(message)
    return replace(
        observation,
        name=name,
        source_url=source_url,
        observed_at=observation.observed_at.astimezone(UTC),
        source_project_id=(
            observation.source_project_id.strip() or None
            if observation.source_project_id is not None
            else None
        ),
        application_url=(
            observation.application_url.strip() or None
            if observation.application_url is not None
            else None
        ),
        state=optional_text(observation.state),
        district=optional_text(observation.district),
        locality=optional_text(observation.locality),
        application_status=resolve_status(
            explicit_status=observation.application_status,
            application_start=observation.application_start,
            application_end=observation.application_end,
            observed_at=observation.observed_at,
        ),
        price_min=(
            observation.price_min.quantize(Decimal("0.01"))
            if observation.price_min is not None
            else None
        ),
        price_max=(
            observation.price_max.quantize(Decimal("0.01"))
            if observation.price_max is not None
            else None
        ),
        latitude=(
            observation.latitude.quantize(Decimal("0.000001"))
            if observation.latitude is not None
            else None
        ),
        longitude=(
            observation.longitude.quantize(Decimal("0.000001"))
            if observation.longitude is not None
            else None
        ),
    )
