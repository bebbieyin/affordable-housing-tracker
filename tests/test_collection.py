"""Exercise all verified collectors together using fixture-backed transport."""

from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup

from collectors import __main__ as collection
from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip, runner

FIXTURES = Path(__file__).parent / "fixtures"
COMMIT_SHA = "b" * 40
SOURCES = ["rumah_selangorku", "rumawip", "pr1ma", "residensi_madani"]


def fixture(source: str, name: str) -> str:
    """Read a saved public portal fixture."""
    return FIXTURES.joinpath(source, name + ".html").read_text()


def card(source: str, name: str, project_id: str) -> str:
    """Limit a captured catalogue to one project without changing its markup."""
    soup = BeautifulSoup(fixture(source, name), "html.parser")
    return str(soup.select_one(f'a[href$="/{project_id}"]'))


def install_transport(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, pages: list[str]
) -> None:
    """Keep real collectors and parsing while replacing only HTTP transport."""
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(module, "create_session", Mock(return_value=session))
    monkeypatch.setattr(module, "load_robots", Mock(return_value=object()))
    monkeypatch.setattr(
        module, "fetch_page", Mock(side_effect=[Mock(text=page) for page in pages])
    )


def install_portals(monkeypatch: pytest.MonkeyPatch) -> None:
    """Supply actual fixtures for both LPHS categories and the other three portals."""
    install_transport(
        monkeypatch,
        rumah_selangorku,
        [
            card("rumah_selangorku", "rsk_list", "Z9EpAevk"),
            fixture("rumah_selangorku", "rsk_unknown"),
            card("rumah_selangorku", "kmm_list", "a2nGw1lw"),
            fixture("rumah_selangorku", "kmm_open"),
        ],
    )
    install_transport(
        monkeypatch,
        rumawip,
        [
            card("rumawip", "list", "SgXzLIpQvWW2ZbkFlMq2bxHuXMMgX1"),
            fixture("rumawip", "open"),
        ],
    )
    soup = BeautifulSoup(fixture("pr1ma", "live_central"), "html.parser")
    for code in ("B", "W", "F"):
        wrapper = soup.select_one(f"#state-{code} .mainpropertywrapper")
        for image in list(wrapper.select(".propertycardimage")):
            if not image.select_one('a[href$="/bandar-madani-bukit-jalil"]'):
                image.parent.decompose()
        if not wrapper.select(".propertycardimage"):
            wrapper.string = "No property available"
    install_transport(monkeypatch, pr1ma, [str(soup), fixture("pr1ma", "live_open")])
    install_transport(
        monkeypatch,
        residensi_madani,
        [card("residensi_madani", "list", "13"), fixture("residensi_madani", "open")],
    )


def test_all_four_real_collectors_share_one_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real parsing produces separate source runs including both LPHS schemes."""
    install_portals(monkeypatch)
    writer = Mock(side_effect=SOURCES)
    monkeypatch.setattr(runner, "persist_collection", writer)
    run_ids = collection.collect_all(Mock(), COMMIT_SHA)
    assert list(run_ids) == SOURCES
    outcomes = [call.kwargs for call in writer.call_args_list]
    assert [outcome["source"] for outcome in outcomes] == SOURCES
    assert all(outcome["status"] == "success" for outcome in outcomes)
    assert all(outcome["commit_sha"] == COMMIT_SHA for outcome in outcomes)
    assert {p.scheme for p in outcomes[0]["observations"]} == {
        "rumah_selangorku",
        "komersial_mampu_milik",
    }
    assert [outcome["observations"][0].scheme for outcome in outcomes[1:]] == SOURCES[
        1:
    ]


def test_failed_portal_does_not_stop_actual_later_collectors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A robots-policy outage records failure while later portals still update."""
    install_portals(monkeypatch)
    monkeypatch.setattr(
        rumawip, "load_robots", Mock(side_effect=requests.Timeout("policy"))
    )
    writer = Mock(side_effect=SOURCES)
    monkeypatch.setattr(runner, "persist_collection", writer)
    assert list(collection.collect_all(Mock(), COMMIT_SHA)) == SOURCES
    outcomes = [call.kwargs for call in writer.call_args_list]
    assert [outcome["status"] for outcome in outcomes] == [
        "success",
        "failed",
        "success",
        "success",
    ]
    assert outcomes[1]["observations"] == []
    assert outcomes[1]["error"] == "Timeout: policy"


def test_cli_closes_database_after_persistence_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A database failure propagates and still releases the CLI connection."""
    connection = Mock()
    monkeypatch.setattr(collection, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(
        collection, "collect_all", Mock(side_effect=RuntimeError("SQL"))
    )
    monkeypatch.setattr("sys.argv", ["collectors", COMMIT_SHA])
    with pytest.raises(RuntimeError, match="SQL"):
        collection.main()
    connection.close.assert_called_once()
