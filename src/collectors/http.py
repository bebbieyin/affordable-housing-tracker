"""Fetch public portal pages with robots checks, bounded waits, and pacing."""

import time
from http import HTTPStatus
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT = (
    "AffordableHousingTracker/0.1 "
    "(+https://github.com/bebbieyin/affordable-housing-tracker)"
)
TIMEOUT = (5, 20)


def create_session() -> requests.Session:
    """Create an identifiable HTTP session for one portal collection."""
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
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
