"""Collect public Residensi Madani project details."""

import argparse
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from http import HTTPStatus
from urllib.parse import parse_qs, urljoin, urlsplit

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

PORTAL = "https://residensimadani.jwp.gov.my"
STATUSES = {
    "Permohonan dibuka": "open",
    "Permohonan ditutup": "closed",
    "Projek akan dibuka": "upcoming",
    "Permohonan akan dibuka": "upcoming",
    "project.draf": "upcoming",
}
MONTHS = {
    name: number
    for number, name in enumerate(
        (
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ),
        1,
    )
}


def project_url(href: str, source_url: str) -> str:
    """Retain the opaque official ID, independent of project or scheme naming."""
    target = urlsplit(urljoin(source_url, href))
    parts = target.path.split("/")
    if (
        (target.scheme, target.netloc) != ("https", "residensimadani.jwp.gov.my")
        or len(parts) != 3  # noqa: PLR2004 - /projek/<id>
        or parts[1] != "projek"
        or not parts[2]
    ):
        message = "Residensi Madani project link left the official project path"
        raise ValueError(message)
    return f"{PORTAL}{target.path}"


def parse_project_links(html: str, source_url: str) -> tuple[str, ...]:
    """Read catalogue cards without interpreting presence as an opening."""
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("a.project-card[href]")
    if not cards:
        message = "No Residensi Madani project cards found; verify source markup"
        raise ValueError(message)
    return tuple(
        dict.fromkeys(project_url(str(card["href"]), source_url) for card in cards)
    )


def parse_next_page(html: str, source_url: str) -> str | None:
    """Follow the explicit next control without leaving or looping the catalogue."""
    soup = BeautifulSoup(html, "html.parser")
    anchor = soup.select_one('.pagination a[rel="next"]')
    if anchor is None:
        return None
    link = urljoin(source_url, str(anchor["href"]))
    target = urlsplit(link)
    origin = urlsplit(source_url)
    query = parse_qs(target.query)
    current = parse_qs(origin.query)
    if (
        (target.scheme, target.netloc, target.path)
        != (origin.scheme, origin.netloc, origin.path)
        or {k: v for k, v in query.items() if k != "page"}
        != {k: v for k, v in current.items() if k != "page"}
        or int(query.get("page", ["0"])[0]) <= int(current.get("page", ["1"])[0])
    ):
        message = "Residensi Madani pagination left its catalogue or did not advance"
        raise ValueError(message)
    return link


def parse_upcoming_links(html: str, source_url: str) -> set[str]:
    """Read the catalogue's draft/upcoming labels without claiming an opening."""
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for card in soup.select("a.project-card[href]"):
        badge = card.select_one(".project-status")
        if (
            badge is not None
            and STATUSES.get(badge.get_text(" ", strip=True)) == "upcoming"
        ):
            links.add(project_url(str(card["href"]), source_url))
    return links


def parse_card_images(html: str, source_url: str) -> dict[str, str]:
    """Read catalogue card images; the detail page does not repeat the URL."""
    soup = BeautifulSoup(html, "html.parser")
    images = {}
    for card in soup.select("a.project-card[href]"):
        image = card.select_one(".project-card-img[style]")
        found = (
            re.search(r"url\(['\"]?(https://[^'\")]+)", str(image["style"]))
            if image
            else None
        )
        if found:
            images[project_url(str(card["href"]), source_url)] = found.group(1)
    return images


def application_date(value: str | None) -> date | None:
    """Read the portal's English abbreviated dates; absent dates remain unknown."""
    if value in (None, "Tiada Maklumat", ""):
        return None
    day, month, year = value.split()
    return date(int(year), MONTHS[month], int(day))


def completion_date(value: str | None) -> date | None:
    """Read expected completion written as 2032-04-30, 30-06-2030 or 31/01/2026."""
    if value in (None, "Tiada Maklumat", ""):
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    day_first = re.fullmatch(r"(\d{2})([-/])(\d{2})\2(\d{4})", value)
    if day_first is None:
        message = f"Unrecognised Tarikh Dijangka Siap format: {value!r}"
        raise ValueError(message)
    day, _, month, year = day_first.groups()
    return date(int(year), int(month), int(day))


def parse_sizes(soup: BeautifulSoup) -> list[int]:
    """Read each offered type's "Luas" cell, given in square feet (kps)."""
    sizes = []
    for cell in soup.select(".project-details-text table tbody td"):
        size = re.fullmatch(r"(\d[\d,]*) kps", cell.get_text(" ", strip=True))
        if size:
            sizes.append(int(size.group(1).replace(",", "")))
    return sizes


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


def parse_project(
    html: str,
    source_url: str,
    observed_at: datetime,
    *,
    upcoming: bool = False,
    image_url: str | None = None,
) -> ProjectObservation:
    """Extract official facts; completion and stock never set application status."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one(".project-details-text h1")
    information = soup.select_one(".project-information")
    if title is None or information is None:
        message = "Residensi Madani detail page is missing its title or information"
        raise ValueError(message)
    fields = {}
    for section in information.select("section"):
        label = section.select_one("strong")
        value = section.select_one("p")
        if label is not None and value is not None:
            fields[label.get_text(" ", strip=True)] = value.get_text(" ", strip=True)
    status_node = soup.select_one(".project-details-bigimg span")
    catalogue_status = "upcoming" if upcoming else "unknown"
    status = (
        STATUSES.get(status_node.get_text(" ", strip=True), catalogue_status)
        if status_node
        else catalogue_status
    )
    area_node = soup.select_one(".project-details-summary .uil-map-marker-shield")
    locality = state = None
    if area_node is not None:
        locality, state = parse_area(area_node.parent.get_text(" ", strip=True))
    prices = []
    for row in soup.select(".project-details-text table tbody tr"):
        cells = row.select("td")
        text = cells[-1].get_text(" ", strip=True)
        if text.startswith("RM "):
            prices.append(Decimal(text.removeprefix("RM ").replace(",", "")))
    sizes = parse_sizes(soup)
    # Units opened for application; the portal publishes no remaining count.
    units = re.fullmatch(r"\d[\d,]*", fields.get("Bilangan Unit Dibuka", ""))
    latitude = longitude = None
    coordinates = soup.select_one(
        '.project-details-text iframe[src*="maps.google.com/maps"]'
    )
    if coordinates is not None:
        values = (
            parse_qs(urlsplit(str(coordinates["src"])).query)
            .get("q", [""])[0]
            .split(",")
        )
        if len(values) == 2:  # noqa: PLR2004 - latitude, longitude
            try:
                latitude, longitude = (Decimal(value.strip()) for value in values)
            except InvalidOperation:
                # Some official maps use garbled degrees/minutes/seconds text.
                # Keep the listing without inventing a decimal map location.
                latitude = longitude = None
    # Shares Residensi Wilayah's free-text details, where some projects state tenure.
    description = soup.select_one(".project-details-text").get_text(" ", strip=True)
    canonical_url = project_url(source_url, source_url)
    # Keep the project context; users follow the official login link from here.
    return normalize_observation(
        ProjectObservation(
            source_url=canonical_url,
            source_project_id=urlsplit(canonical_url).path.rsplit("/", 1)[1],
            name=title.get_text(" ", strip=True),
            scheme="residensi_madani",
            observed_at=observed_at,
            application_url=canonical_url,
            image_url=image_url,
            developer_name=fields.get("Pemaju"),
            tenure=explicit_tenure(description),
            locality=locality,
            state=state,
            application_status=status,
            price_min=min(prices) if prices else None,
            price_max=max(prices) if prices else None,
            size_min_sqft=min(sizes) if sizes else None,
            size_max_sqft=max(sizes) if sizes else None,
            units_total=int(units.group().replace(",", "")) if units else None,
            application_start=application_date(fields.get("Tarikh Buka Permohonan")),
            application_end=application_date(fields.get("Tarikh Tutup Permohonan")),
            expected_completion=completion_date(fields.get("Tarikh Dijangka Siap")),
            latitude=latitude,
            longitude=longitude,
        )
    )


def access_stopped(error: Exception) -> bool:
    """Stop requests after robots denial, redirects, access denial or throttling."""
    return isinstance(error, PermissionError) or (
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
    )


def collect_projects() -> CollectionResult:
    """Traverse public catalogue pages and retain only successful detail checks."""
    observations = []
    errors = []
    seen = set()
    with create_session() as session:
        policy = load_robots(session, PORTAL)
        url = PORTAL + "/projek"
        while url is not None:
            try:
                page = fetch_page(session, url, policy)
                links = parse_project_links(page.text, url)
                upcoming_links = parse_upcoming_links(page.text, url)
                card_images = parse_card_images(page.text, url)
                next_page = parse_next_page(page.text, url)
            except (requests.RequestException, ValueError, PermissionError) as error:
                errors.append(f"Catalogue {url}: {type(error).__name__}: {error}")
                break
            for link in links:
                if link in seen:
                    continue
                seen.add(link)
                try:
                    detail = fetch_page(session, link, policy)
                    observations.append(
                        parse_project(
                            detail.text,
                            link,
                            datetime.now(UTC),
                            upcoming=link in upcoming_links,
                            image_url=card_images.get(link),
                        )
                    )
                except (
                    requests.RequestException,
                    ValueError,
                    ArithmeticError,
                    KeyError,
                    PermissionError,
                ) as error:
                    errors.append(f"Project {link}: {type(error).__name__}: {error}")
                    if access_stopped(error):
                        return CollectionResult(tuple(observations), tuple(errors))
            url = next_page
    return CollectionResult(tuple(observations), tuple(errors))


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
