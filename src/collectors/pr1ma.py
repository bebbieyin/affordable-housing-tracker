"""Collect PR1MA Central Region after obtaining the required reuse permission."""

import argparse
import re
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from collectors.http import create_session, fetch_page, load_robots
from collectors.normalization import (
    explicit_tenure,
    normalize_observation,
    optional_text,
)
from collectors.runner import CollectionResult, run_collections
from database import connect_database
from persistence import ProjectObservation

PORTAL = "https://www.pr1ma.my"
CATALOGUE = PORTAL + "/region/central"
STATES = {
    "B": "Selangor",
    "W": "W.P. Kuala Lumpur",
    "F": "W.P. Putrajaya",
}
AREA_NAMES = {
    "Selangor": "Selangor",
    "Wilayah Persekutuan Kuala Lumpur": "W.P. Kuala Lumpur",
    "Wilayah Persekutuan Putrajaya": "W.P. Putrajaya",
}
STATUSES = {
    "Open For Registration": "open",
    "Open for Sale": "open",
    "Limited Unit": "open",
    "Fully Sold": "closed",
}


def project_url(href: str) -> str:
    """Use the canonical official detail URL as identity; no numeric ID is exposed."""
    target = urlsplit(urljoin(CATALOGUE, href))
    parts = target.path.split("/")
    if (
        (target.scheme, target.netloc) != ("https", "www.pr1ma.my")
        or len(parts) != 3  # noqa: PLR2004 - /properties/<slug>
        or parts[1] != "properties"
        or not parts[2]
    ):
        message = "PR1MA link left the official property path"
        raise ValueError(message)
    return PORTAL + target.path


def parse_catalogue(html: str) -> dict[str, tuple[str, str | None]]:
    """Read only the three Central state panels, excluding featured properties."""
    soup = BeautifulSoup(html, "html.parser")
    projects = {}
    for code, state in STATES.items():
        panel = soup.select_one(f"#state-{code} .mainpropertywrapper")
        if panel is None:
            message = "PR1MA Central state panel missing; verify source markup"
            raise ValueError(message)
        cards = panel.select(".propertycardimage")
        if not cards and "No property available" not in panel.get_text(" ", strip=True):
            message = "PR1MA state panel has neither cards nor explicit empty result"
            raise ValueError(message)
        for image in cards:
            card = image.parent
            link = image.select_one("a[href]")
            area = card.select_one(".propertylocation")
            if link is None or area is None:
                message = "PR1MA card is missing its project link or area"
                raise ValueError(message)
            locality, separator, territory = area.get_text(" ", strip=True).rpartition(
                ","
            )
            if not separator or AREA_NAMES.get(territory.strip()) != state:
                continue
            projects[project_url(str(link["href"]))] = (state, optional_text(locality))
    return projects


def parse_project(
    html: str,
    source_url: str,
    observed_at: datetime,
    state: str,
    locality: str | None,
) -> ProjectObservation:
    """Include explicit registration, sale and limited-unit availability badges."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("title")
    details = soup.select_one(".homesdetail")
    if title is None or details is None or state not in STATES.values():
        message = "PR1MA detail is missing its title, facts or permitted territory"
        raise ValueError(message)
    name, separator, _ = title.get_text(" ", strip=True).partition(" - Properties")
    if not separator or not name:
        message = "PR1MA detail title changed; verify source markup"
        raise ValueError(message)
    status = details.select_one(".propertystatus")
    price = details.select_one(".propertydetailswrapper .price")
    amount = (
        re.fullmatch(r"RM\s*([\d,]+(?:\.\d{2})?)\*?", price.get_text(strip=True))
        if price
        else None
    )
    image = details.select_one("img.propertyhero[src]")
    # Some descriptions state tenure; linked brochure PDFs are not read.
    description = details.select_one(".propertyparagraph")
    # The first key fact reads like "Apartment 650 Units": the whole project.
    unit_fact = details.select_one(".detailsitem")
    units = (
        re.search(r"(\d[\d,]*) Units$", unit_fact.get_text(" ", strip=True))
        if unit_fact
        else None
    )
    # Key facts list floor plans, e.g. "Type A :859 Sqft (3 Bedrooms, 2 Bathrooms)".
    sizes = []
    for plan in soup.select('#Keyfact a[href*="/Floor_Plan/"] li'):
        size = re.search(
            r":\s*(\d[\d,]*)\s*sqft", plan.get_text(" ", strip=True), re.IGNORECASE
        )
        if size:
            sizes.append(int(size.group(1).replace(",", "")))
    latitude = longitude = None
    map_frame = soup.select_one(
        '.access-section .map iframe[src*="www.google.com/maps/embed"]'
    )
    if map_frame is not None:
        coordinates = re.search(
            r"!2d(-?\d+(?:\.\d+)?)!3d(-?\d+(?:\.\d+)?)", str(map_frame["src"])
        )
        if coordinates:
            longitude, latitude = (Decimal(value) for value in coordinates.groups())
    canonical_url = project_url(source_url)
    return normalize_observation(
        ProjectObservation(
            source_url=canonical_url,
            name=name,
            scheme="pr1ma",
            # Central detail pages do not explicitly identify the developer.
            # Key-handover contacts and project brands are not developer evidence.
            developer_name=None,
            tenure=explicit_tenure(
                description.get_text(" ", strip=True) if description else None
            ),
            observed_at=observed_at,
            application_url=canonical_url,
            image_url=urljoin(PORTAL, str(image["src"]).strip()) if image else None,
            state=state,
            locality=locality,
            application_status=STATUSES.get(status.get_text(" ", strip=True), "unknown")
            if status
            else "unknown",
            price_min=Decimal(amount.group(1).replace(",", "")) if amount else None,
            size_min_sqft=min(sizes) if sizes else None,
            size_max_sqft=max(sizes) if sizes else None,
            units_total=int(units.group(1).replace(",", "")) if units else None,
            latitude=latitude,
            longitude=longitude,
        )
    )


def collect_projects() -> CollectionResult:
    """Fetch the single catalogue and its scoped details; requires written consent."""
    observations = []
    errors = []
    with create_session() as session:
        policy = load_robots(session, PORTAL)
        page = fetch_page(session, CATALOGUE, policy)
        projects = parse_catalogue(page.text)
        for url, (state, locality) in projects.items():
            try:
                detail = fetch_page(session, url, policy)
                observations.append(
                    parse_project(detail.text, url, datetime.now(UTC), state, locality)
                )
            except (
                requests.RequestException,
                ValueError,
                ArithmeticError,
                PermissionError,
            ) as error:
                errors.append(f"Project {url}: {type(error).__name__}: {error}")
                if isinstance(error, PermissionError) or (
                    isinstance(error, requests.HTTPError)
                    and error.response is not None
                    and (
                        error.response.is_redirect
                        or error.response.status_code
                        in {
                            HTTPStatus.UNAUTHORIZED,
                            HTTPStatus.FORBIDDEN,
                            HTTPStatus.TOO_MANY_REQUESTS,
                        }
                    )
                ):
                    break
    return CollectionResult(tuple(observations), tuple(errors))


def main() -> None:
    """Persist a manual permitted collection using the existing SQL recorder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collector")
    arguments = parser.parse_args()
    connection = connect_database()
    try:
        run_ids = run_collections(
            connection, [("pr1ma", collect_projects)], arguments.commit_sha
        )
        print(f"PR1MA Central collection run: {run_ids['pr1ma']}")  # noqa: T201 - CLI output
    finally:
        connection.close()


if __name__ == "__main__":
    main()
