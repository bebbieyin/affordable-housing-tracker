"""Fetch public portal pages with robots checks, bounded waits, and pacing."""

import ssl
import time
from http import HTTPStatus
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from requests import certs
from requests.adapters import HTTPAdapter

USER_AGENT = (
    "AffordableHousingTracker/0.1 "
    "(+https://github.com/bebbieyin/affordable-housing-tracker)"
)
TIMEOUT = (5, 20)
# Since 2026-10-16 the JWP servers send *.jwp.gov.my without its DigiCert
# intermediate. Supplying that public certificate completes the chain; it is
# still verified against DigiCert's root. Recheck when *.jwp.gov.my is renewed
# (it expires 2027-03-03): a different intermediate would need adding here.
JWP_INTERMEDIATE = Path(__file__).with_name(
    "digicert_global_g2_tls_rsa_sha256_2020_ca1.pem"
)
JWP_PORTALS = (
    "https://residensiwilayah.jwp.gov.my/",
    "https://residensimadani.jwp.gov.my/",
)


class IntermediateAdapter(HTTPAdapter):
    """Verify a portal against the usual roots plus one missing intermediate."""

    def __init__(self, intermediate: Path) -> None:
        """Trust the standard root list and the supplied intermediate only."""
        self.ssl_context = ssl.create_default_context(cafile=certs.where())
        self.ssl_context.load_verify_locations(cadata=intermediate.read_text())
        super().__init__()

    def init_poolmanager(self, *args: object, **kwargs: object) -> None:
        """Use the supplemented trust for every connection to the portal."""
        super().init_poolmanager(*args, ssl_context=self.ssl_context, **kwargs)


def create_session() -> requests.Session:
    """Create an identifiable HTTP session for one portal collection."""
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    adapter = IntermediateAdapter(JWP_INTERMEDIATE)
    for portal in JWP_PORTALS:
        session.mount(portal, adapter)
    return session


def load_robots(session: requests.Session, source_url: str) -> RobotFileParser:
    """Read a portal's public policy once; an unavailable policy stops collection."""
    source = urlsplit(source_url)
    robots_url = urlunsplit((source.scheme, source.netloc, "/robots.txt", "", ""))
    response = session.get(robots_url, timeout=TIMEOUT, allow_redirects=False)
    policy = RobotFileParser(robots_url)
    if response.status_code == HTTPStatus.NOT_FOUND:
        policy.parse([])
        return policy
    response.raise_for_status()
    if response.is_redirect:
        message = "Robots policy redirected; verify the canonical portal URL"
        raise requests.HTTPError(message, response=response)
    policy.parse(response.text.splitlines())
    return policy


def fetch_page(
    session: requests.Session, url: str, policy: RobotFileParser
) -> requests.Response:
    """Fetch only permitted pages, respecting crawl delay and request rate."""
    target = urlsplit(url)
    origin = urlsplit(policy.url)
    if (target.scheme, target.netloc) != (origin.scheme, origin.netloc):
        message = "Robots policy belongs to a different portal origin"
        raise ValueError(message)
    if not policy.can_fetch(USER_AGENT, url):
        message = "Portal robots policy disallows this URL"
        raise PermissionError(message)
    delay = max(1, policy.crawl_delay(USER_AGENT) or 0)
    rate = policy.request_rate(USER_AGENT)
    if rate is not None:
        delay = max(delay, rate.seconds / rate.requests)
    time.sleep(delay)
    response = session.get(url, timeout=TIMEOUT, allow_redirects=False)
    response.raise_for_status()
    if response.is_redirect:
        message = "Portal redirected; verify the canonical URL and its robots policy"
        raise requests.HTTPError(message, response=response)
    return response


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
