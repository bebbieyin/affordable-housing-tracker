"""Collect public RUMAWIP / Residensi Wilayah project details."""

import argparse
from datetime import datetime

from collectors import jwp
from collectors.normalization import optional_text
from collectors.runner import CollectionResult, run_collections
from database import connect_database
from persistence import ProjectObservation

PORTAL = "https://residensiwilayah.jwp.gov.my"


def parse_area(value: str) -> tuple[str | None, str | None]:
    """Read the locality and state exactly as the portal names them."""
    locality, state = (optional_text(part) for part in value.rsplit(",", 1))
    return locality, state


SITE = jwp.JwpPortal(PORTAL, "Residensi Wilayah", "rumawip", parse_area)


def parse_project(
    html: str,
    source_url: str,
    observed_at: datetime,
    *,
    upcoming: bool = False,
    image_url: str | None = None,
) -> ProjectObservation:
    """Extract one Residensi Wilayah detail page using the shared JWP parser."""
    return jwp.parse_project(
        SITE, html, source_url, observed_at, upcoming=upcoming, image_url=image_url
    )


def collect_projects() -> CollectionResult:
    """Collect the Residensi Wilayah catalogue and its project details."""
    return jwp.collect_projects(SITE)


def main() -> None:
    """Persist a manual collection through the existing SQL run recorder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collector")
    arguments = parser.parse_args()
    connection = connect_database()
    try:
        run_ids = run_collections(
            connection, [("rumawip", collect_projects)], arguments.commit_sha
        )
        print(f"Residensi Wilayah collection run: {run_ids['rumawip']}")  # noqa: T201 - CLI output
    finally:
        connection.close()


if __name__ == "__main__":
    main()
