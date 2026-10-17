"""Collect public Residensi Madani project details."""

import argparse
from datetime import datetime

from collectors import jwp
from collectors.normalization import optional_text
from collectors.runner import CollectionResult, run_collections
from database import connect_database
from persistence import ProjectObservation

PORTAL = "https://residensimadani.jwp.gov.my"


def parse_area(value: str) -> tuple[str | None, str | None]:
    """Read an optional locality followed by the officially named territory."""
    parts = value.rsplit(",", 1)
    locality = optional_text(parts[0]) if "," in value else None
    state = optional_text(parts[-1])
    state = {
        "Kuala Lumpur": "W.P. Kuala Lumpur",
        "Putrajaya": "W.P. Putrajaya",
        "Labuan": "W.P. Labuan",
    }.get(state, state)
    return locality, state


SITE = jwp.JwpPortal(PORTAL, "Residensi Madani", "residensi_madani", parse_area)


def parse_project(
    html: str,
    source_url: str,
    observed_at: datetime,
    *,
    upcoming: bool = False,
    image_url: str | None = None,
) -> ProjectObservation:
    """Extract one Residensi Madani detail page using the shared JWP parser."""
    return jwp.parse_project(
        SITE, html, source_url, observed_at, upcoming=upcoming, image_url=image_url
    )


def collect_projects() -> CollectionResult:
    """Collect the Residensi Madani catalogue and its project details."""
    return jwp.collect_projects(SITE)


def main() -> None:
    """Persist a manual collection through the existing SQL run recorder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collector")
    arguments = parser.parse_args()
    connection = connect_database()
    try:
        run_ids = run_collections(
            connection, [("residensi_madani", collect_projects)], arguments.commit_sha
        )
        print(f"Residensi Madani collection run: {run_ids['residensi_madani']}")  # noqa: T201 - CLI output
    finally:
        connection.close()


if __name__ == "__main__":
    main()
