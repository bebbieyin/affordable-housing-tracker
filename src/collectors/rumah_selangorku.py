"""Collect Rumah Selangorku and Komersial Mampu Milik projects."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from http import HTTPStatus
from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from collectors.http import create_session, fetch_page, load_robots
from collectors.normalization import normalize_observation, optional_text
from collectors.runner import CollectionResult, run_collections
from database import connect_database
from persistence import ProjectObservation

PORTAL = "https://ehartanah.lphs.gov.my"
SCHEMES = {
    "Rumah Selangorku": "rumah_selangorku",
    "Komersial Mampu Milik": "komersial_mampu_milik",
}
CATEGORY_CODES = ("R01", "K01")
MAX_LATITUDE = 90


def project_url(href: str, source_url: str) -> str:
    """Require official detail links and use one identity for both URL forms."""
    target = urlsplit(urljoin(source_url, href))
    origin = urlsplit(source_url)
    path = target.path.removeprefix("/index.php")
    if (target.scheme, target.netloc) != (origin.scheme, origin.netloc) or not (
        path.startswith("/projects/")
        and len(path.split("/")) == 3  # noqa: PLR2004 - /projects/<id>
        and bool(path.rsplit("/", 1)[1])
    ):
        message = (
            "Rumah Selangorku project card links outside the official project path"
        )
        raise ValueError(message)
    return f"{target.scheme}://{target.netloc}{path}"


def parse_project_links(html: str, source_url: str) -> tuple[str, ...]:
    """Read project-card links without treating listed projects as open."""
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(".hartanah-card")
    if not cards:
        message = (
            "No Rumah Selangorku project cards found; verify the source page markup"
        )
        raise ValueError(message)
    links = []
    for card in cards:
        anchor = card.find_parent("a", href=True)
        if anchor is None:
            message = "Rumah Selangorku project card has no official detail link"
            raise ValueError(message)
        link = project_url(str(anchor["href"]), source_url)
        if link not in links:
            links.append(link)
    return tuple(links)


def parse_areas(html: str, source_url: str) -> dict[str, tuple[str | None, ...]]:
    """Read the area from catalogue cards, not developer addresses."""
    soup = BeautifulSoup(html, "html.parser")
    areas = {}
    for card in soup.select(".hartanah-card"):
        anchor = card.find_parent("a", href=True)
        area = card.select_one(".hartanah-card-info p")
        if anchor is not None and area is not None:
            parts = area.get_text(" ", strip=True).split(",")
            if len(parts) == 3:  # noqa: PLR2004 - locality, district, state
                areas[project_url(str(anchor["href"]), source_url)] = tuple(
                    None if part.strip() == "TIADA" else optional_text(part)
                    for part in parts
                )
    return areas


def parse_card_images(html: str, source_url: str) -> dict[str, str]:
    """Read catalogue card images; the detail page is not used for them."""
    soup = BeautifulSoup(html, "html.parser")
    images = {}
    for card in soup.select(".hartanah-card"):
        anchor = card.find_parent("a", href=True)
        image = card.select_one(".hartanah-card-img img[src]")
        if anchor is not None and image is not None:
            images[project_url(str(anchor["href"]), source_url)] = urljoin(
                source_url, str(image["src"])
            )
    return images


def parse_next_page(html: str, source_url: str) -> str | None:
    """Follow the catalogue's explicit next link while retaining its category."""
    soup = BeautifulSoup(html, "html.parser")
    anchor = soup.select_one('.pagination a[aria-label="Next"]')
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
        or query.get("projek_type") != current.get("projek_type")
        or int(query.get("page", ["0"])[0]) <= int(current.get("page", ["1"])[0])
    ):
        message = "Rumah Selangorku pagination left its category or did not advance"
        raise ValueError(message)
    return link


def parse_project(
    html: str,
    source_url: str,
    observed_at: datetime,
    area: tuple[str | None, ...] = (None, None, None),
    image_url: str | None = None,
) -> ProjectObservation:
    """Read project facts, keeping stock separate from application status."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h1.h3")
    badge = soup.select_one(".property-type-badge")
    if title is None or badge is None:
        message = "Rumah Selangorku detail page is missing its title or category"
        raise ValueError(message)
    scheme = SCHEMES.get(badge.get_text(" ", strip=True))
    if scheme is None:
        message = (
            "Rumah Selangorku detail page is outside the included housing categories"
        )
        raise ValueError(message)
    price = soup.select_one(".property-price")
    price_min = None
    if price is not None:
        text = price.get_text(" ", strip=True)
        if text.startswith("Dari RM "):
            price_min = Decimal(text.removeprefix("Dari RM ").replace(",", ""))
    latitude = longitude = None
    map_frame = soup.select_one("#gmap_canvas")
    if map_frame is not None:
        coordinates = (
            parse_qs(urlsplit(str(map_frame.get("src", ""))).query)
            .get("q", [""])[0]
            .split(",")
        )
        if len(coordinates) == 2:  # noqa: PLR2004 - latitude, longitude
            try:
                latitude, longitude = (Decimal(value) for value in coordinates)
            except InvalidOperation:
                # Some entries use degrees/minutes/seconds text; keep the map unknown.
                latitude = longitude = None
            # Some portal entries are swapped (longitude first); never guess a fix.
            if latitude is not None and abs(latitude) > MAX_LATITUDE:
                latitude = longitude = None
    hint = soup.select_one(".baki-unit-callout__hint")
    status = "unknown"
    if hint is not None and hint.get_text(" ", strip=True) == (
        "Unit terhad — mohon segera"
    ):
        status = "open"
    canonical_url = project_url(source_url, source_url)
    locality, district, state = area
    return normalize_observation(
        ProjectObservation(
            source_url=canonical_url,
            source_project_id=urlsplit(canonical_url).path.rsplit("/", 1)[1],
            name=title.get_text(" ", strip=True),
            scheme=scheme,
            observed_at=observed_at,
            # The official detail page is a safe starting point for application
            # instructions; developer registration may use a different process.
            application_url=canonical_url,
            image_url=image_url,
            locality=locality,
            district=district,
            state=state,
            application_status=status,
            price_min=price_min,
            latitude=latitude,
            longitude=longitude,
        )
    )


def collect_projects() -> CollectionResult:
    """Traverse both public categories, retaining successes when a page fails."""
    observations = {}
    errors = []
    seen_projects = set()
    with create_session() as session:
        policy = load_robots(session, PORTAL)
        for code in CATEGORY_CODES:
            url = f"{PORTAL}/projects?projek_type={code}"
            while url is not None:
                try:
                    page = fetch_page(session, url, policy)
                    links = parse_project_links(page.text, url)
                    areas = parse_areas(page.text, url)
                    card_images = parse_card_images(page.text, url)
                    next_page = parse_next_page(page.text, url)
                except (
                    requests.RequestException,
                    ValueError,
                    PermissionError,
                ) as error:
                    errors.append(f"Catalogue {url}: {type(error).__name__}: {error}")
                    if isinstance(error, requests.HTTPError) and (
                        error.response is not None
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
                        return CollectionResult(
                            tuple(observations.values()), tuple(errors)
                        )
                    break
                for link in links:
                    if link in seen_projects:
                        continue
                    seen_projects.add(link)
                    try:
                        detail = fetch_page(session, link, policy)
                        observation = parse_project(
                            detail.text,
                            link,
                            datetime.now(UTC),
                            areas.get(link, (None, None, None)),
                            card_images.get(link),
                        )
                        observations[observation.source_project_id] = observation
                    except (
                        requests.RequestException,
                        ValueError,
                        ArithmeticError,
                        PermissionError,
                    ) as error:
                        errors.append(
                            f"Project {link}: {type(error).__name__}: {error}"
                        )
                        if isinstance(error, requests.HTTPError) and (
                            error.response is not None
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
                            return CollectionResult(
                                tuple(observations.values()), tuple(errors)
                            )
                url = next_page
    return CollectionResult(tuple(observations.values()), tuple(errors))


def main() -> None:
    """Persist a manual collection with configured SQL access and its code version."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collector")
    arguments = parser.parse_args()
    connection = connect_database()
    try:
        run_ids = run_collections(
            connection, [("rumah_selangorku", collect_projects)], arguments.commit_sha
        )
        print(f"Rumah Selangorku collection run: {run_ids['rumah_selangorku']}")  # noqa: T201 - CLI output
    finally:
        connection.close()


if __name__ == "__main__":
    main()
