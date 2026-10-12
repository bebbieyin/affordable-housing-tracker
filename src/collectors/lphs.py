"""Discover public LPHS project links; detailed project collection is separate."""

from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


def parse_project_links(html: str, source_url: str) -> tuple[str, ...]:
    """Read project-card links without treating listed projects as open."""
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(".hartanah-card")
    if not cards:
        message = "No LPHS project cards found; verify the source page markup"
        raise ValueError(message)
    links = []
    origin = urlsplit(source_url)
    for card in cards:
        anchor = card.find_parent("a", href=True)
        if anchor is None:
            message = "LPHS project card has no official detail link"
            raise ValueError(message)
        href = str(anchor["href"])
        link = urljoin(source_url, href)
        target = urlsplit(link)
        if (target.scheme, target.netloc) != (
            origin.scheme,
            origin.netloc,
        ) or not target.path.startswith("/index.php/projects/"):
            message = "LPHS project card links outside the official project path"
            raise ValueError(message)
        if link not in links:
            links.append(link)
    return tuple(links)
