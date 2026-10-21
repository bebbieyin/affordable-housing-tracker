"""Exercise all verified collectors together using fixture-backed transport."""

from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup
from mssql_python import OperationalError

from collectors import __main__ as collection
from collectors import (
    jwp,
    pr1ma,
    residensi_madani,
    rumah_selangorku,
    rumawip,
    runner,
)

FIXTURES = Path(__file__).parent / "fixtures"
COMMIT_SHA = "b" * 40
SOURCES = ["rumah_selangorku", "rumawip", "pr1ma", "residensi_madani"]


@pytest.fixture(autouse=True)
def no_live_snapshot(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Collection parser tests must not publish to real storage."""
    publish = Mock()
    monkeypatch.setattr(collection, "publish_snapshot", publish)
    return publish


@pytest.fixture(autouse=True)
def no_run_cleanup(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Collection parser tests use a mock connection, so skip SQL run cleanup."""
    cleanup = Mock(return_value=0)
    monkeypatch.setattr(collection, "prune_collection_runs", cleanup)
    return cleanup


@pytest.fixture(autouse=True)
def no_deprecations(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Collection parser tests use a mock connection, so skip deprecation reads."""
    deprecated = Mock(return_value={})
    monkeypatch.setattr(runner, "deprecated_projects", deprecated)
    return deprecated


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
    # Both JWP portals share one transport; RUMAWIP is collected before Madani.
    install_transport(
        monkeypatch,
        jwp,
        [
            card("rumawip", "list", "SgXzLIpQvWW2ZbkFlMq2bxHuXMMgX1"),
            fixture("rumawip", "open"),
            card("residensi_madani", "list", "13"),
            fixture("residensi_madani", "open"),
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
    # RUMAWIP's policy check fails, so only Madani's pages are fetched over JWP.
    monkeypatch.setattr(
        jwp, "load_robots", Mock(side_effect=[requests.Timeout("policy"), object()])
    )
    jwp.fetch_page.side_effect = [
        Mock(text=card("residensi_madani", "list", "13")),
        Mock(text=fixture("residensi_madani", "open")),
    ]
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


@pytest.mark.parametrize(
    ("module", "transport", "catalogue_name", "detail_name"),
    [
        (rumawip, jwp, "list", "open"),
        (pr1ma, pr1ma, "central", "detail"),
        (residensi_madani, jwp, "list", "open"),
    ],
)
@pytest.mark.parametrize("blocked", ["first_detail", "all_details", "catalogue"])
def test_robots_blocks_skip_pages_and_record_incomplete_runs(  # noqa: PLR0913 - pytest parameters
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType,
    transport: ModuleType,
    catalogue_name: str,
    detail_name: str,
    blocked: str,
) -> None:
    """Skip denied details, retain allowed checks and report missing coverage."""
    source = module.__name__.rsplit(".", 1)[1]
    soup = BeautifulSoup(fixture(source, catalogue_name), "html.parser")
    for pagination in soup.select(".pagination"):
        pagination.decompose()
    catalogue = str(soup)
    url = pr1ma.CATALOGUE if module is pr1ma else module.PORTAL + "/projek"
    links = list(
        module.parse_catalogue(catalogue)
        if module is pr1ma
        else jwp.parse_project_links(module.SITE, soup, url)
    )
    assert len(links) > 1
    pages = [Mock(text=catalogue)]
    for index, link in enumerate(links):
        pages.append(
            PermissionError(f"Portal robots policy disallows this URL: {link}")
            if index == 0 or blocked == "all_details"
            else Mock(text=fixture(source, detail_name))
        )
    if blocked == "catalogue":
        pages = [PermissionError(f"Portal robots policy disallows this URL: {url}")]
    install_transport(monkeypatch, transport, [])
    transport.fetch_page.side_effect = pages
    writer = Mock(return_value="run-id")
    monkeypatch.setattr(runner, "persist_collection", writer)
    monkeypatch.setattr(runner, "send_collection_alert", Mock())

    runner.run_collections(Mock(), [(source, module.collect_projects)], COMMIT_SHA)

    outcome = writer.call_args.kwargs
    expected_urls = links[1:] if blocked == "first_detail" else []
    assert [p.source_url for p in outcome["observations"]] == expected_urls
    assert outcome["status"] == ("partial" if expected_urls else "failed")
    assert "PermissionError" in outcome["error"]
    assert (url if blocked == "catalogue" else links[0]) in outcome["error"]
    assert transport.fetch_page.call_count == len(pages)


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


def test_failed_run_cleanup_does_not_stop_alert_delivery(
    monkeypatch: pytest.MonkeyPatch, no_run_cleanup: Mock
) -> None:
    """Old run cleanup is housekeeping; a SQL failure must not block alerts."""
    install_portals(monkeypatch)
    monkeypatch.setattr(runner, "persist_collection", Mock(side_effect=SOURCES))
    no_run_cleanup.side_effect = OperationalError("timeout", "private details")
    delivery = Mock()
    monkeypatch.setattr(collection, "deliver_project_alerts", delivery)
    summary = Mock()
    monkeypatch.setattr(collection, "send_run_report", summary)

    assert list(collection.collect_all(Mock(), COMMIT_SHA)) == SOURCES
    delivery.assert_called_once()
    assert summary.call_args.args[0].failures == [
        ("Collection history cleanup", "OperationalError")
    ]


@pytest.mark.parametrize("stage", ["connection", "cleanup"])
def test_sql_lifecycle_failures_alert_without_database_access(
    monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """Startup and close errors alert independently of the SQL connection."""
    error = OperationalError("timeout", "private connection details")
    connection = Mock()
    connector = Mock(return_value=connection)
    if stage == "connection":
        connector.side_effect = error
    else:
        connection.close.side_effect = error
    monkeypatch.setattr(collection, "connect_database", connector)
    collect = Mock(return_value={})
    monkeypatch.setattr(collection, "collect_all", collect)
    alert = Mock()
    monkeypatch.setattr(collection, "send_run_failure", alert)

    with pytest.raises(OperationalError):
        collection.run_collection(COMMIT_SHA)

    alert.assert_called_once_with(
        "SQL connection" if stage == "connection" else "SQL connection cleanup", error
    )
    if stage == "connection":
        collect.assert_not_called()
    else:
        connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("operation", "stage"),
    [
        ("run_collections", "Portal collection and SQL persistence"),
        ("publish_snapshot", "Listings snapshot update"),
        ("prune_collection_runs", "Collection history cleanup"),
        ("deliver_project_alerts", "Subscriber alert delivery"),
    ],
)
def test_unexpected_pipeline_failures_still_send_summary(
    monkeypatch: pytest.MonkeyPatch, operation: str, stage: str
) -> None:
    """Any interrupted stage reports safe failure details in its summary."""
    results = {"pr1ma": "run-id"}
    monkeypatch.setattr(collection, "run_collections", Mock(return_value=results))
    monkeypatch.setattr(collection, "deliver_project_alerts", Mock())
    monkeypatch.setattr(
        collection, operation, Mock(side_effect=RuntimeError("private secret"))
    )
    summary = Mock()
    monkeypatch.setattr(collection, "send_run_report", summary)

    with pytest.raises(RuntimeError, match="private secret"):
        collection.collect_all(Mock(), COMMIT_SHA)

    summary.assert_called_once()
    assert summary.call_args.args[0].failures == [(stage, "RuntimeError")]


def test_interrupted_persistence_reports_previous_source_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Already committed sources remain visible when the next source cannot save."""
    install_portals(monkeypatch)
    monkeypatch.setattr(
        runner,
        "persist_collection",
        Mock(side_effect=["saved-run", OperationalError("timeout", "private")]),
    )
    summary = Mock()
    monkeypatch.setattr(collection, "send_run_report", summary)
    delivery = Mock()
    monkeypatch.setattr(collection, "deliver_project_alerts", delivery)

    with pytest.raises(OperationalError):
        collection.collect_all(Mock(), COMMIT_SHA)

    report = summary.call_args.args[0]
    assert report.collections == [("rumah_selangorku", "success", [])]
    assert report.failures == [
        ("Portal collection and SQL persistence", "OperationalError")
    ]
    delivery.assert_not_called()
