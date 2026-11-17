"""Exercise migrations and observation persistence against a real test SQL server."""

import json
import os
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup
from mssql_python import Connection, Error, connect

from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip
from collectors.__main__ import collect_all
from collectors.runner import CollectionResult, run_collections
from database import apply_migrations
from listings import (
    get_project,
    get_project_history,
    list_filters,
    search_projects,
)
from persistence import (
    ProjectObservation,
    deprecated_projects,
    persist_collection,
    prune_collection_runs,
    utc_timestamp,
)
from project_notifications import deliver_project_alerts
from source_health import list_source_health
from telegram_alerts import RunReport
from tests.test_collection import install_portals

CHECKED_AT = datetime(2026, 10, 12, 1, tzinfo=UTC)
COMMIT_SHA = "a" * 40


@pytest.fixture(scope="module")
def migrated_database() -> Iterator[Connection]:
    """Apply migrations to the explicitly configured housing_test database."""
    configuration = os.environ.get("SQL_TEST_CONNECTION_STRING")
    if configuration is None:
        pytest.skip("Set SQL_TEST_CONNECTION_STRING for SQL integration tests")
    connection = connect(configuration)
    cursor = connection.cursor()
    cursor.execute("SELECT DB_NAME()")
    assert cursor.fetchone()[0] == "housing_test", (
        "Use a dedicated housing_test database"
    )
    cursor.close()
    apply_migrations(connection)
    yield connection
    connection.close()


@pytest.fixture
def database(migrated_database: Connection) -> Connection:
    """Clear only test data between cases, retaining the migrated schema."""
    with migrated_database.cursor() as cursor:
        cursor.execute("DELETE dbo.subscriber_daily_checks")
        cursor.execute("DELETE dbo.project_notifications")
        cursor.execute("DELETE dbo.notification_baselines")
        cursor.execute("DELETE dbo.project_history")
        cursor.execute("DELETE dbo.projects")
        cursor.execute("DELETE dbo.collection_runs")
    migrated_database.commit()
    return migrated_database


def observation(**changes: object) -> ProjectObservation:
    """Create an official observation with optional field changes."""
    project = ProjectObservation(
        source_project_id="official-01",
        source_url="https://official.example/projects/01",
        name="Projek Rumah Contoh",
        scheme="rumah_selangorku",
        state="Selangor",
        district="Petaling",
        application_status="open",
        price_min=Decimal("150000.00"),
        application_start=date(2026, 10, 1),
        observed_at=CHECKED_AT,
    )
    return replace(project, **changes)


def save_run(
    connection: Connection,
    observations: Sequence[ProjectObservation],
    status: Literal["success", "partial", "failed"] = "success",
    checked_at: datetime = CHECKED_AT,
) -> str:
    """Persist a collection with known UTC timestamps and code version."""
    return persist_collection(
        connection,
        source="official_portal",
        observations=observations,
        started_at=checked_at - timedelta(minutes=1),
        finished_at=checked_at + timedelta(minutes=1),
        status=status,
        error=None if status == "success" else "Portal collection incomplete",
        commit_sha=COMMIT_SHA,
    )


def fetch_rows(connection: Connection, sql: str) -> list[tuple[object, ...]]:
    """Read test assertions without changing persisted values."""
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return [tuple(row) for row in cursor.fetchall()]


def test_migrations_are_repeatable(database: Connection) -> None:
    """Applying the same migration twice keeps one ledger record and all tables."""
    apply_migrations(database)
    assert fetch_rows(database, "SELECT name FROM dbo.schema_migrations") == [
        ("001_observations.sql",),
        ("002_project_image.sql",),
        ("003_project_developer.sql",),
        ("004_project_tenure.sql",),
        ("005_project_size_units.sql",),
        ("006_project_expected_completion.sql",),
        ("007_project_notifications.sql",),
        ("008_notification_alert_type.sql",),
        ("009_subscriber_daily_checks.sql",),
        ("010_project_retrieval_status.sql",),
        ("011_project_retrieval_status_deprecated.sql",),
    ]
    assert len(fetch_rows(database, "SELECT name FROM sys.tables")) == 7  # noqa: PLR2004


def test_notification_category_migration_preserves_pending_alerts(
    database: Connection,
) -> None:
    """Legacy openings and updates retain their category and delivery history."""
    migration = Path("src/migrations/008_notification_alert_type.sql").read_text()
    with database.cursor() as cursor:
        cursor.execute(
            "CREATE TABLE #notification_migration "
            "(message nvarchar(max) NOT NULL, delivered_at datetime2 NULL)"
        )
        cursor.execute(
            "INSERT #notification_migration (message, delivered_at) VALUES "
            "(N'🏡 Applications open' + NCHAR(10) + N'Pending project', NULL), "
            "(N'🔔 Open project updated' + NCHAR(10) + N'Updated project', NULL), "
            "(N'🏡 Applications open' + NCHAR(10) + N'Delivered project', "
            "SYSUTCDATETIME())"
        )
        cursor.execute(
            migration.replace("dbo.project_notifications", "#notification_migration")
        )
        cursor.execute(
            "SELECT alert_type, message, "
            "CASE WHEN delivered_at IS NULL THEN 0 ELSE 1 END "
            "FROM #notification_migration ORDER BY message"
        )
        rows = {row[1]: (row[0], row[2]) for row in cursor.fetchall()}
        assert rows == {
            "🏡 New Project\nPending project": ("opening", 0),
            "🔔 Open project updated\nUpdated project": ("update", 0),
            "🏡 Applications open\nDelivered project": ("opening", 1),
        }
        cursor.execute("DROP TABLE #notification_migration")
    database.commit()


def test_repeat_observation_updates_check_time_without_history(
    database: Connection,
) -> None:
    """Stable identities and unchanged values do not produce duplicates or changes."""
    save_run(database, [observation()])
    later = CHECKED_AT + timedelta(days=1)
    save_run(database, [observation(observed_at=later, price_min=Decimal(150000))])

    assert fetch_rows(
        database,
        "SELECT name, first_seen, last_seen, price_min, application_start, latitude "
        "FROM dbo.projects",
    ) == [
        (
            "Projek Rumah Contoh",
            utc_timestamp(CHECKED_AT),
            utc_timestamp(later),
            Decimal("150000.00"),
            date(2026, 10, 1),
            None,
        )
    ]
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []


def test_new_image_url_updates_project_without_history(database: Connection) -> None:
    """A rotating image URL is stored but is not a meaningful project change."""
    save_run(database, [observation(image_url="https://example.test/a")])
    later = CHECKED_AT + timedelta(days=1)
    save_run(
        database, [observation(observed_at=later, image_url="https://example.test/b")]
    )

    assert fetch_rows(database, "SELECT image_url FROM dbo.projects") == [
        ("https://example.test/b",)
    ]
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []


def test_changes_preserve_previous_values(database: Connection) -> None:
    """Official price and status changes retain the previous successful snapshot."""
    save_run(database, [observation()])
    later = CHECKED_AT + timedelta(days=1)
    run_id = save_run(
        database,
        [
            observation(
                observed_at=later,
                price_min=Decimal(160000),
                application_status="closed",
            )
        ],
    )
    history = fetch_rows(
        database,
        "SELECT previous_values, current_values, observed_at, "
        "CONVERT(varchar(36), run_id) "
        "FROM dbo.project_history",
    )
    assert len(history) == 1
    previous, current, timestamp, saved_run_id = history[0]
    assert json.loads(previous)["price_min"] == "150000.00"
    assert json.loads(previous)["application_status"] == "open"
    assert json.loads(current)["application_status"] == "closed"
    assert timestamp == utc_timestamp(later)
    assert saved_run_id.lower() == run_id


def test_identical_names_remain_distinct(database: Connection) -> None:
    """Use official IDs and stable source URLs rather than project names."""
    save_run(
        database,
        [
            observation(),
            observation(source_project_id="official-02"),
            observation(
                source_project_id=None,
                source_url="https://official.example/projects/03",
            ),
            observation(
                source_project_id=None,
                source_url="https://official.example/projects/04",
            ),
        ],
    )
    save_run(
        database,
        [
            observation(
                source_project_id=None,
                source_url="https://official.example/projects/03",
            )
        ],
    )
    projects = fetch_rows(database, "SELECT project_id FROM dbo.projects")
    assert len(projects) == 4  # noqa: PLR2004


def test_failed_and_partial_runs_preserve_unobserved_projects(
    database: Connection,
) -> None:
    """Failed collections and absent projects never create false closures."""
    save_run(database, [observation(), observation(source_project_id="official-02")])
    later = CHECKED_AT + timedelta(days=1)
    failed_id = save_run(database, [observation(application_status="closed")], "failed")
    save_run(database, [observation(observed_at=later)], "partial")

    assert fetch_rows(
        database,
        "SELECT source_project_id, application_status, last_seen "
        "FROM dbo.projects ORDER BY source_project_id",
    ) == [
        ("official-01", "open", utc_timestamp(later)),
        ("official-02", "open", utc_timestamp(CHECKED_AT)),
    ]
    runs = fetch_rows(
        database,
        "SELECT CONVERT(varchar(36), run_id), started_at, finished_at, status, "
        "observed_count, error, commit_sha FROM dbo.collection_runs",
    )
    failed = next(row for row in runs if row[0].lower() == failed_id)
    assert failed[1:] == (
        utc_timestamp(CHECKED_AT - timedelta(minutes=1)),
        utc_timestamp(CHECKED_AT + timedelta(minutes=1)),
        "failed",
        0,
        "Portal collection incomplete",
        COMMIT_SHA,
    )
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []


@pytest.mark.parametrize("status", ["success", "partial", "failed"])
def test_unobserved_projects_hide_and_recover_without_duplicate_alerts(
    database: Connection, status: Literal["success", "partial", "failed"]
) -> None:
    """Retrieval outcomes change visibility without rewriting official facts."""
    original = observation()
    second = observation(
        source_project_id="official-02", scheme="pr1ma", district="Klang"
    )
    initial_run = save_run(database, [original, second])
    later = CHECKED_AT + timedelta(days=1)
    observed = [] if status == "failed" else [replace(original, observed_at=later)]

    save_run(database, observed, status)

    expected_status = "missing" if status == "success" else "error"
    assert fetch_rows(
        database,
        "SELECT retrieval_status, application_status, last_seen, "
        "LOWER(CONVERT(varchar(36), last_run_id)) FROM dbo.projects "
        "WHERE source_project_id = 'official-02'",
    ) == [(expected_status, "open", utc_timestamp(CHECKED_AT), initial_run)]
    assert [project["source_project_id"] for project in search_projects(database)] == (
        [] if status == "failed" else ["official-01"]
    )
    assert list_filters(database) == (
        {"schemes": [], "areas": []}
        if status == "failed"
        else {"schemes": ["rumah_selangorku"], "areas": ["Petaling", "Selangor"]}
    )

    save_run(
        database,
        [replace(project, observed_at=later) for project in (original, second)],
    )

    assert {project["source_project_id"] for project in search_projects(database)} == {
        "official-01",
        "official-02",
    }
    assert "Klang" in list_filters(database)["areas"]
    assert fetch_rows(database, "SELECT retrieval_status FROM dbo.projects") == [
        ("success",),
        ("success",),
    ]
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []
    assert (
        fetch_rows(database, "SELECT notification_id FROM dbo.project_notifications")
        == []
    )


def test_repeatedly_unobserved_project_is_deprecated_and_recovers(
    database: Connection,
) -> None:
    """Three unsuccessful runs deprecate a project; observing it restores it quietly."""
    original = observation()
    second = observation(
        source_project_id="official-02",
        source_url="https://official.example/projects/02",
    )
    save_run(database, [original, second])
    expected = ["error", "error", "deprecated", "deprecated"]
    newly = [None, None, True, False]
    for day in range(1, 5):
        later = CHECKED_AT + timedelta(days=day)
        save_run(database, [replace(original, observed_at=later)], "partial", later)
        assert fetch_rows(
            database,
            "SELECT retrieval_status FROM dbo.projects "
            "WHERE source_project_id = 'official-02'",
        ) == [(expected[day - 1],)]
        assert deprecated_projects(database, "official_portal") == (
            {} if newly[day - 1] is None else {second.source_url: newly[day - 1]}
        )

    recovered = CHECKED_AT + timedelta(days=5)
    save_run(
        database,
        [replace(project, observed_at=recovered) for project in (original, second)],
        checked_at=recovered,
    )

    assert fetch_rows(database, "SELECT retrieval_status FROM dbo.projects") == [
        ("success",),
        ("success",),
    ]
    assert deprecated_projects(database, "official_portal") == {}
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []
    assert (
        fetch_rows(database, "SELECT notification_id FROM dbo.project_notifications")
        == []
    )


def test_deprecated_project_no_longer_listed_becomes_missing(
    database: Connection,
) -> None:
    """A fully successful run without the deprecated project marks it missing."""
    original = observation()
    second = observation(
        source_project_id="official-02",
        source_url="https://official.example/projects/02",
    )
    save_run(database, [original, second])
    for day in range(1, 4):
        later = CHECKED_AT + timedelta(days=day)
        save_run(database, [replace(original, observed_at=later)], "partial", later)
    later = CHECKED_AT + timedelta(days=4)

    save_run(database, [replace(original, observed_at=later)], checked_at=later)

    assert fetch_rows(
        database,
        "SELECT retrieval_status FROM dbo.projects "
        "WHERE source_project_id = 'official-02'",
    ) == [("missing",)]


def test_never_observed_project_stops_repeating_errors(database: Connection) -> None:
    """Persist broken-link errors, silence repeats, and reset after recovery."""
    error = "Project https://official.example/projects/broken: HTTPError: 404"
    collect = Mock(
        return_value=CollectionResult(observations=(observation(),), errors=(error,))
    )
    for attempt in range(5):
        report = RunReport()
        run_collections(database, [("official_portal", collect)], COMMIT_SHA, report)
        expected_errors = [error]
        if attempt == 2:  # noqa: PLR2004 - third consecutive failed run
            expected_errors = [f"Marked deprecated after 3 failed runs — {error}"]
        elif attempt > 2:  # noqa: PLR2004 - subsequent runs are silenced
            expected_errors = []
        assert report.collections == [
            (
                "official_portal",
                "partial" if expected_errors else "success",
                expected_errors,
            )
        ]
    assert (
        fetch_rows(database, "SELECT status, error FROM dbo.collection_runs")
        == [("partial", error)] * 5
    )
    assert fetch_rows(database, "SELECT source_project_id FROM dbo.projects") == [
        ("official-01",)
    ]

    collect.return_value = CollectionResult(observations=(observation(),))
    run_collections(database, [("official_portal", collect)], COMMIT_SHA)
    collect.return_value = CollectionResult(
        observations=(observation(),), errors=(error,)
    )
    report = RunReport()
    run_collections(database, [("official_portal", collect)], COMMIT_SHA, report)
    assert report.collections == [("official_portal", "partial", [error])]


def test_retrieval_failure_does_not_hide_another_source(database: Connection) -> None:
    """A failed portal leaves other schemes' successfully checked projects visible."""
    save_run(database, [observation()])
    persist_collection(
        database,
        source="another_portal",
        observations=[observation(scheme="pr1ma")],
        started_at=CHECKED_AT,
        finished_at=CHECKED_AT,
        status="success",
        commit_sha=COMMIT_SHA,
    )

    save_run(database, [], "failed")

    assert [project["scheme"] for project in search_projects(database)] == ["pr1ma"]


def test_pruning_keeps_recent_and_referenced_runs(database: Connection) -> None:
    """Only unreferenced runs older than six months are deleted."""
    first = save_run(database, [observation()])
    changed = save_run(database, [observation(price_min=Decimal(160000))])
    failed = save_run(database, [], status="failed")
    latest = save_run(database, [observation(price_min=Decimal(160000))])

    assert prune_collection_runs(database, CHECKED_AT + timedelta(days=150)) == 0
    prune_collection_runs(database, CHECKED_AT + timedelta(days=200))
    remaining = {
        str(row[0])
        for row in fetch_rows(database, "SELECT run_id FROM dbo.collection_runs")
    }
    # History refers to the changed run; the project refers to the latest run.
    assert remaining == {changed, latest}
    assert first not in remaining
    assert failed not in remaining


def test_unknown_values_and_unicode_round_trip(database: Connection) -> None:
    """Unknown source values stay NULL and text is stored without losing Unicode."""
    save_run(
        database,
        [
            observation(
                name="Residensi 示例", application_status="unknown", price_min=None
            )
        ],
    )
    assert fetch_rows(
        database,
        "SELECT name, application_status, price_min, longitude FROM dbo.projects",
    ) == [("Residensi 示例", "unknown", None, None)]


def test_listing_filters_and_filter_values_use_persisted_records(
    database: Connection,
) -> None:
    """Combined API filters match stored open projects and hide unknown status."""
    save_run(
        database,
        [
            observation(),
            observation(
                source_project_id="official-02",
                name="Residensi Shah Alam",
                scheme="pr1ma",
                district="Shah Alam",
            ),
            observation(
                source_project_id="official-03",
                name="Closed Project",
                application_status="closed",
            ),
            observation(
                source_project_id="official-04",
                name="Unknown Project",
                application_status="unknown",
            ),
        ],
    )

    assert search_projects(database, scheme="pr1ma", area="Shah", search="Contoh") == []
    matching = search_projects(
        database, scheme="pr1ma", area="Shah", search="Shah Alam"
    )
    assert [project["name"] for project in matching] == ["Residensi Shah Alam"]
    assert [project["name"] for project in search_projects(database)] == [
        "Projek Rumah Contoh",
        "Residensi Shah Alam",
    ]
    assert list_filters(database) == {
        "schemes": ["pr1ma", "rumah_selangorku"],
        "areas": ["Petaling", "Selangor", "Shah Alam"],
    }


def test_project_detail_and_history_match_persisted_changes(
    database: Connection,
) -> None:
    """Detail and history APIs expose stored current and previous values."""
    save_run(database, [observation()])
    later = CHECKED_AT + timedelta(days=1)
    save_run(database, [observation(observed_at=later, price_min=Decimal(160000))])
    project_id = fetch_rows(database, "SELECT project_id FROM dbo.projects")[0][0]

    detail = get_project(database, project_id)
    history = get_project_history(database, project_id)

    assert detail is not None
    assert detail["price_min"] == float(Decimal("160000.00"))
    assert detail["last_seen"] == utc_timestamp(later).replace(tzinfo=UTC).isoformat()
    assert history is not None
    assert len(history) == 1
    assert history[0]["previous_values"]["price_min"] == "150000.00"
    assert history[0]["current_values"]["price_min"] == "160000"
    assert get_project_history(database, project_id + 1) is None


def test_failed_collection_hides_listing_and_keeps_successful_check_age(
    database: Connection,
) -> None:
    """Failed collection metadata does not change a project's last good check."""
    save_run(database, [observation()])
    project_id = fetch_rows(database, "SELECT project_id FROM dbo.projects")[0][0]
    save_run(database, [observation(application_status="closed")], "failed")

    listing = get_project(database, project_id)
    assert listing is not None
    assert listing["application_status"] == "open"
    assert (
        listing["last_seen"]
        == utc_timestamp(CHECKED_AT).replace(tzinfo=UTC).isoformat()
    )
    assert search_projects(database) == []


def test_failed_write_rolls_back_the_entire_run(database: Connection) -> None:
    """A persistence error leaves no partial project updates or successful run."""
    save_run(database, [observation()])
    with pytest.raises(Error):
        save_run(
            database,
            [
                observation(price_min=Decimal(160000)),
                observation(source_project_id="official-02", name="x" * 513),
            ],
        )
    assert fetch_rows(database, "SELECT price_min FROM dbo.projects") == [
        (Decimal("150000.00"),)
    ]
    assert len(fetch_rows(database, "SELECT run_id FROM dbo.collection_runs")) == 1
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []


def collect_successful_example() -> CollectionResult:
    """Return a source-backed observation for the orchestration integration test."""
    return CollectionResult(observations=(observation(),))


def collect_partial_example() -> CollectionResult:
    """Observe one known project while another detail page is unavailable."""
    return CollectionResult(
        observations=(observation(observed_at=CHECKED_AT + timedelta(days=1)),),
        errors=("Another public project detail page was unavailable",),
    )


def collect_failed_example() -> CollectionResult:
    """Represent a portal parsing failure without any successful observation."""
    message = "Official source layout changed"
    raise ValueError(message)


def test_collector_outcomes_preserve_existing_projects(database: Connection) -> None:
    """Independent portal failures and partial results use real SQL transactions."""
    persist_collection(
        database,
        source="rumah_selangorku",
        observations=(observation(), observation(source_project_id="official-02")),
        started_at=CHECKED_AT,
        finished_at=CHECKED_AT,
        status="success",
        commit_sha=COMMIT_SHA,
    )

    run_collections(
        database,
        [
            ("unavailable_portal", collect_failed_example),
            ("rumah_selangorku", collect_partial_example),
            ("other_portal", collect_successful_example),
        ],
        COMMIT_SHA,
    )

    assert fetch_rows(
        database,
        "SELECT source, status, observed_count, commit_sha FROM dbo.collection_runs "
        "WHERE source != 'rumah_selangorku' ORDER BY source",
    ) == [
        ("other_portal", "success", 1, COMMIT_SHA),
        ("unavailable_portal", "failed", 0, COMMIT_SHA),
    ]
    assert fetch_rows(
        database,
        "SELECT source_project_id, application_status, last_seen "
        "FROM dbo.projects WHERE source = 'rumah_selangorku' "
        "ORDER BY source_project_id",
    ) == [
        ("official-01", "open", utc_timestamp(CHECKED_AT + timedelta(days=1))),
        ("official-02", "open", utc_timestamp(CHECKED_AT)),
    ]
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []


def test_rumah_selangorku_collector_persists_only_successful_details(
    database: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real source parsing and SQL preserve a failed project's last successful facts."""
    fixtures = Path(__file__).parent / "fixtures" / "rumah_selangorku"
    old_time = CHECKED_AT - timedelta(days=1)
    rsk_url = rumah_selangorku.PORTAL + "/projects/Z9EpAevk"
    kmm_url = rumah_selangorku.PORTAL + "/projects/a2nGw1lw"
    rsk = rumah_selangorku.parse_project(
        fixtures.joinpath("rsk_unknown.html").read_text(),
        rsk_url,
        old_time,
        rumah_selangorku.parse_areas(
            BeautifulSoup(
                fixtures.joinpath("rsk_list.html").read_text(), "html.parser"
            ),
            rumah_selangorku.PORTAL,
        )[rsk_url],
    )
    kmm = rumah_selangorku.parse_project(
        fixtures.joinpath("kmm_open.html").read_text(),
        kmm_url,
        old_time,
        rumah_selangorku.parse_areas(
            BeautifulSoup(
                fixtures.joinpath("kmm_list.html").read_text(), "html.parser"
            ),
            rumah_selangorku.PORTAL,
        )[kmm_url],
    )
    persist_collection(
        database,
        source="rumah_selangorku",
        observations=(rsk, kmm),
        started_at=old_time,
        finished_at=old_time,
        status="success",
        commit_sha=COMMIT_SHA,
    )
    rsk_list = BeautifulSoup(
        fixtures.joinpath("rsk_list.html").read_text(), "html.parser"
    )
    kmm_list = BeautifulSoup(
        fixtures.joinpath("kmm_list.html").read_text(), "html.parser"
    )
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(rumah_selangorku, "create_session", Mock(return_value=session))
    monkeypatch.setattr(rumah_selangorku, "load_robots", Mock(return_value=object()))
    monkeypatch.setattr(
        rumah_selangorku,
        "fetch_page",
        Mock(
            side_effect=[
                Mock(text=str(rsk_list.select_one('a[href$="/Z9EpAevk"]'))),
                requests.HTTPError("503"),
                Mock(text=str(kmm_list.select_one('a[href$="/a2nGw1lw"]'))),
                Mock(text=fixtures.joinpath("kmm_open.html").read_text()),
            ]
        ),
    )
    run_ids = run_collections(
        database, [("rumah_selangorku", rumah_selangorku.collect_projects)], COMMIT_SHA
    )
    rows = fetch_rows(
        database,
        "SELECT source_project_id, application_status, last_seen FROM dbo.projects "
        "ORDER BY source_project_id",
    )
    stored = {row[0]: row[1:] for row in rows}
    assert stored["Z9EpAevk"] == ("unknown", utc_timestamp(old_time))
    assert stored["a2nGw1lw"][0] == "open"
    assert stored["a2nGw1lw"][1] > utc_timestamp(old_time)
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT status, observed_count, commit_sha FROM dbo.collection_runs "
            "WHERE run_id = ?",
            (run_ids["rumah_selangorku"],),
        )
        assert tuple(cursor.fetchone()) == ("partial", 1, COMMIT_SHA)
    assert fetch_rows(database, "SELECT history_id FROM dbo.project_history") == []
    # A complete portal outage cannot change either successfully stored project.
    monkeypatch.setattr(
        rumah_selangorku, "load_robots", Mock(side_effect=requests.HTTPError("503"))
    )
    run_collections(
        database, [("rumah_selangorku", rumah_selangorku.collect_projects)], COMMIT_SHA
    )
    assert (
        fetch_rows(
            database,
            "SELECT source_project_id, application_status, last_seen FROM dbo.projects "
            "ORDER BY source_project_id",
        )
        == rows
    )


def test_public_listings(database: Connection) -> None:
    """Discovery excludes ambiguous/closed projects and detail retains unknown facts."""
    save_run(
        database,
        [
            observation(),
            observation(source_project_id="unknown", application_status="unknown"),
            observation(source_project_id="closed", application_status="closed"),
            observation(
                source_project_id="upcoming",
                application_status="upcoming",
                name="Upcoming home",
            ),
        ],
    )
    projects = search_projects(database)
    assert [project["application_status"] for project in projects] == ["open"]
    project = projects[0]
    assert project["application_status"] == "open"
    assert project["price_min"] == float(observation().price_min)
    assert project["application_start"] == "2026-10-01"
    assert project["last_seen"] == CHECKED_AT.isoformat()
    assert project["locality"] is None
    assert project["latitude"] is None
    assert get_project(database, project["project_id"]) == project
    assert get_project(database, -1) is None
    save_run(database, [observation(application_status="closed")])
    assert search_projects(database) == []
    assert (
        get_project(database, project["project_id"])["application_status"] == "closed"
    )


def test_rumawip_identity_rechecks_and_failures(
    database: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real SQL keeps renamed projects unique and failed checks leave facts intact."""
    fixtures = Path(__file__).parent / "fixtures" / "rumawip"
    metadata = json.loads(fixtures.joinpath("metadata.json").read_text())
    url = next(
        record["source_url"]
        for record in metadata["fixtures"]
        if record["file"] == "open.html"
    )
    html = fixtures.joinpath("open.html").read_text()
    first = rumawip.parse_project(html, url, CHECKED_AT)
    monkeypatch.setattr(
        rumawip, "collect_projects", Mock(return_value=CollectionResult((first,)))
    )
    run_collections(database, [("rumawip", rumawip.collect_projects)], COMMIT_SHA)
    later = CHECKED_AT + timedelta(days=1)
    renamed = rumawip.parse_project(
        html.replace("RESIDENSI RADIUM EVARA", "RUMAWIP RADIUM EVARA"),
        url + "?label=rumawip",
        later,
    )
    monkeypatch.setattr(
        rumawip, "collect_projects", Mock(return_value=CollectionResult((renamed,)))
    )
    run_collections(database, [("rumawip", rumawip.collect_projects)], COMMIT_SHA)
    run_collections(database, [("rumawip", rumawip.collect_projects)], COMMIT_SHA)
    rows = fetch_rows(
        database,
        "SELECT source, scheme, application_status, first_seen, last_seen "
        "FROM dbo.projects",
    )
    assert rows == [
        ("rumawip", "rumawip", "open", utc_timestamp(CHECKED_AT), utc_timestamp(later))
    ]
    assert len(fetch_rows(database, "SELECT history_id FROM dbo.project_history")) == 1
    monkeypatch.setattr(
        rumawip, "collect_projects", Mock(side_effect=requests.HTTPError("503"))
    )
    run_collections(database, [("rumawip", rumawip.collect_projects)], COMMIT_SHA)
    assert (
        fetch_rows(
            database,
            "SELECT source, scheme, application_status, first_seen, last_seen "
            "FROM dbo.projects",
        )
        == rows
    )
    assert search_projects(database) == []
    project_id = fetch_rows(database, "SELECT project_id FROM dbo.projects")[0][0]
    assert get_project(database, project_id)["locality"] == "Kepong"
    assert fetch_rows(
        database,
        "SELECT status, observed_count FROM dbo.collection_runs "
        "WHERE status = 'failed'",
    ) == [("failed", 0)]


def test_pr1ma_rechecks_and_failed_collection(database: Connection) -> None:
    """Repeated URL identities stay unique; failure preserves the last success."""
    html = (Path(__file__).parent / "fixtures" / "pr1ma" / "live_open.html").read_text()
    url = pr1ma.PORTAL + "/properties/bandar-madani-bukit-jalil"
    first = pr1ma.parse_project(
        html, url, CHECKED_AT, "W.P. Kuala Lumpur", "Bukit Jalil"
    )
    persist_collection(
        database,
        source="pr1ma",
        observations=[first],
        started_at=CHECKED_AT,
        finished_at=CHECKED_AT,
        status="success",
        commit_sha=COMMIT_SHA,
    )
    later = CHECKED_AT + timedelta(days=1)
    rechecked = pr1ma.parse_project(
        html, url, later, "W.P. Kuala Lumpur", "Bukit Jalil"
    )
    persist_collection(
        database,
        source="pr1ma",
        observations=[rechecked],
        started_at=later,
        finished_at=later,
        status="success",
        commit_sha=COMMIT_SHA,
    )
    assert len(search_projects(database)) == 1
    assert not fetch_rows(database, "SELECT history_id FROM dbo.project_history")
    rows = fetch_rows(
        database,
        "SELECT source, application_status, first_seen, last_seen FROM dbo.projects",
    )
    assert rows == [("pr1ma", "open", utc_timestamp(CHECKED_AT), utc_timestamp(later))]
    run_collections(
        database, [("pr1ma", Mock(side_effect=requests.HTTPError("503")))], COMMIT_SHA
    )
    assert (
        fetch_rows(
            database,
            "SELECT source, application_status, first_seen, last_seen "
            "FROM dbo.projects",
        )
        == rows
    )


def test_madani_rechecks_and_failure_preserve_observations(
    database: Connection,
) -> None:
    """Use official IDs across rechecks and retain successful facts after failure."""
    html = (
        Path(__file__).parent / "fixtures" / "residensi_madani" / "open.html"
    ).read_text()
    url = residensi_madani.PORTAL + "/projek/13"
    later = CHECKED_AT + timedelta(days=1)
    for checked_at in (CHECKED_AT, later):
        project = residensi_madani.parse_project(html, url, checked_at)
        persist_collection(
            database,
            source="residensi_madani",
            observations=[project],
            started_at=checked_at,
            finished_at=checked_at,
            status="success",
            commit_sha=COMMIT_SHA,
        )
    assert len(search_projects(database)) == 1
    assert not fetch_rows(database, "SELECT history_id FROM dbo.project_history")
    rows = fetch_rows(
        database,
        "SELECT source, scheme, source_project_id, application_status, "
        "first_seen, last_seen FROM dbo.projects",
    )
    assert rows == [
        (
            "residensi_madani",
            "residensi_madani",
            "13",
            "open",
            utc_timestamp(CHECKED_AT),
            utc_timestamp(later),
        )
    ]
    run_collections(
        database,
        [("residensi_madani", Mock(side_effect=requests.Timeout("unavailable")))],
        COMMIT_SHA,
    )
    assert (
        fetch_rows(
            database,
            "SELECT source, scheme, source_project_id, application_status, "
            "first_seen, last_seen FROM dbo.projects",
        )
        == rows
    )


def test_combined_refresh_rechecks_partial_and_failed_sources(
    database: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All actual fixture collectors persist safely across repeat and failed runs."""
    install_portals(monkeypatch)
    initial = collect_all(database, COMMIT_SHA)
    assert set(initial) == {"rumah_selangorku", "rumawip", "pr1ma", "residensi_madani"}
    assert all(run["status"] == "success" for run in list_source_health(database))
    identities = fetch_rows(
        database,
        "SELECT source, identity_key, project_id FROM dbo.projects "
        "ORDER BY source, identity_key",
    )
    install_portals(monkeypatch)
    repeated = collect_all(database, COMMIT_SHA)
    assert all(initial[source] != repeated[source] for source in initial)
    assert (
        fetch_rows(
            database,
            "SELECT source, identity_key, project_id FROM dbo.projects "
            "ORDER BY source, identity_key",
        )
        == identities
    )
    assert not fetch_rows(database, "SELECT history_id FROM dbo.project_history")
    previous_pr1ma = fetch_rows(
        database,
        "SELECT application_status, last_seen FROM dbo.projects WHERE source = 'pr1ma'",
    )
    previous_kmm = fetch_rows(
        database,
        "SELECT application_status, last_seen FROM dbo.projects "
        "WHERE scheme = 'komersial_mampu_milik'",
    )
    previous_madani = fetch_rows(
        database,
        "SELECT last_run_id FROM dbo.projects WHERE source = 'residensi_madani'",
    )
    project = rumah_selangorku.parse_project(
        (
            Path(__file__).parent / "fixtures" / "rumah_selangorku" / "rsk_unknown.html"
        ).read_text(),
        rumah_selangorku.PORTAL + "/projects/Z9EpAevk",
        datetime.now(UTC),
        rumah_selangorku.parse_areas(
            BeautifulSoup(
                (
                    Path(__file__).parent
                    / "fixtures"
                    / "rumah_selangorku"
                    / "rsk_list.html"
                ).read_text(),
                "html.parser",
            ),
            rumah_selangorku.PORTAL,
        )[rumah_selangorku.PORTAL + "/projects/Z9EpAevk"],
    )
    install_portals(monkeypatch)
    monkeypatch.setattr(
        rumah_selangorku,
        "collect_projects",
        Mock(return_value=CollectionResult((project,), ("KMM detail unavailable",))),
    )
    monkeypatch.setattr(
        pr1ma, "collect_projects", Mock(side_effect=requests.Timeout("catalogue"))
    )
    latest = collect_all(database, COMMIT_SHA)
    outcomes = {run["source"]: run for run in list_source_health(database)}
    assert outcomes["pr1ma"]["status"] == "failed"
    assert outcomes["pr1ma"]["observed_count"] == 0
    assert outcomes["rumah_selangorku"]["status"] == "partial"
    assert outcomes["rumah_selangorku"]["observed_count"] == 1
    assert outcomes["residensi_madani"]["status"] == "success"
    assert all(run["commit_sha"] == COMMIT_SHA for run in outcomes.values())
    assert all(run["run_id"] == latest[source] for source, run in outcomes.items())
    assert all(run["started_at"].endswith("+00:00") for run in outcomes.values())
    assert all("error" not in run for run in outcomes.values())
    assert (
        fetch_rows(
            database,
            "SELECT application_status, last_seen FROM dbo.projects "
            "WHERE source = 'pr1ma'",
        )
        == previous_pr1ma
    )
    assert (
        fetch_rows(
            database,
            "SELECT application_status, last_seen FROM dbo.projects "
            "WHERE scheme = 'komersial_mampu_milik'",
        )
        == previous_kmm
    )
    assert (
        fetch_rows(
            database,
            "SELECT last_run_id FROM dbo.projects WHERE source = 'residensi_madani'",
        )
        != previous_madani
    )
    assert (
        fetch_rows(
            database,
            "SELECT source, identity_key, project_id FROM dbo.projects "
            "ORDER BY source, identity_key",
        )
        == identities
    )
    assert not fetch_rows(database, "SELECT history_id FROM dbo.project_history")


def test_source_health_before_initial_collection(database: Connection) -> None:
    """An uncollected database has no invented successful source outcomes."""
    assert list_source_health(database) == []


def test_developer_is_stored_returned_and_changes_preserve_history(
    database: Connection,
) -> None:
    """Developer facts survive SQL and API reads without duplicate history."""
    save_run(database, [observation()])
    later = CHECKED_AT + timedelta(days=1)
    updated = observation(
        observed_at=later, developer_name="Official Developer Sdn Bhd"
    )
    save_run(database, [updated])
    save_run(database, [updated])
    projects = search_projects(database)
    assert projects[0]["developer_name"] == "Official Developer Sdn Bhd"
    project_id = projects[0]["project_id"]
    assert (
        get_project(database, project_id)["developer_name"]
        == "Official Developer Sdn Bhd"
    )
    history = get_project_history(database, project_id)
    assert len(history) == 1
    assert history[0]["previous_values"]["developer_name"] is None
    assert (
        history[0]["current_values"]["developer_name"] == "Official Developer Sdn Bhd"
    )


def test_tenure_is_stored_returned_and_changes_preserve_history(
    database: Connection,
) -> None:
    """Tenure stays null until stated, and only the two official values are stored."""
    save_run(database, [observation()])
    assert search_projects(database)[0]["tenure"] is None
    later = CHECKED_AT + timedelta(days=1)
    updated = observation(observed_at=later, tenure="leasehold")
    save_run(database, [updated])
    save_run(database, [updated])
    projects = search_projects(database)
    assert projects[0]["tenure"] == "leasehold"
    project_id = projects[0]["project_id"]
    assert get_project(database, project_id)["tenure"] == "leasehold"
    history = get_project_history(database, project_id)
    assert len(history) == 1
    assert history[0]["previous_values"]["tenure"] is None
    assert history[0]["current_values"]["tenure"] == "leasehold"
    with pytest.raises(Error, match="CHECK"):
        save_run(database, [observation(tenure="unknown")])


def test_sizes_and_unit_counts_are_stored_and_changes_preserve_history(
    database: Connection,
) -> None:
    """Whole-number sizes and unit counts round-trip; missing counts stay null."""
    counts = {"size_min_sqft": 850, "size_max_sqft": 900, "units_total": 50}
    save_run(database, [observation(**counts, units_available=49)])
    project = search_projects(database)[0]
    assert {name: project[name] for name in counts} == counts
    assert project["units_available"] == 49  # noqa: PLR2004
    later = CHECKED_AT + timedelta(days=1)
    save_run(database, [observation(observed_at=later, **counts)])
    project = get_project(database, project["project_id"])
    assert project["units_available"] is None
    history = get_project_history(database, project["project_id"])
    assert len(history) == 1
    assert history[0]["previous_values"]["units_available"] == 49  # noqa: PLR2004
    assert history[0]["current_values"]["units_available"] is None


def test_expected_completion_is_stored_and_changes_preserve_history(
    database: Connection,
) -> None:
    """The completion date round-trips as a date; a revised date keeps history."""
    save_run(database, [observation()])
    project = search_projects(database)[0]
    assert project["expected_completion"] is None
    save_run(database, [observation(expected_completion=date(2029, 12, 31))])
    later = CHECKED_AT + timedelta(days=1)
    save_run(
        database,
        [observation(observed_at=later, expected_completion=date(2030, 6, 30))],
    )
    project = get_project(database, project["project_id"])
    assert project["expected_completion"] == "2030-06-30"
    history = get_project_history(database, project["project_id"])
    assert [entry["current_values"]["expected_completion"] for entry in history] == [
        "2029-12-31",
        "2030-06-30",
    ]


def test_notification_baseline_and_repeat_refresh(database: Connection) -> None:
    """The first successful source run suppresses backlog; new openings queue once."""
    save_run(database, [observation()])
    assert (
        fetch_rows(database, "SELECT notification_id FROM dbo.project_notifications")
        == []
    )
    save_run(database, [observation(), observation(source_project_id="new")])
    save_run(database, [observation(), observation(source_project_id="new")])
    assert (
        len(
            fetch_rows(
                database, "SELECT notification_id FROM dbo.project_notifications"
            )
        )
        == 1
    )


@pytest.mark.parametrize("previous_status", ["unknown", "closed"])
def test_status_opening_and_meaningful_updates_queue_once(
    database: Connection, previous_status: str
) -> None:
    """Persist transitions and price/date changes, ignoring cosmetics and rechecks."""
    save_run(database, [observation(application_status=previous_status)])
    opened = observation()
    save_run(database, [opened])
    save_run(database, [opened])
    repriced = replace(opened, price_min=Decimal("160000.00"))
    save_run(database, [repriced])
    save_run(database, [replace(repriced, image_url="https://example.test/image")])
    save_run(database, [replace(repriced, application_end=date(2026, 12, 31))])
    assert (
        len(
            fetch_rows(
                database, "SELECT notification_id FROM dbo.project_notifications"
            )
        )
        == 3  # noqa: PLR2004
    )


def test_partial_baseline_and_failed_scrapes_create_no_false_alerts(
    database: Connection,
) -> None:
    """Wait for a complete source baseline and preserve all facts on failure."""
    save_run(database, [observation()], "partial")
    assert fetch_rows(database, "SELECT source FROM dbo.notification_baselines") == []
    save_run(database, [observation(), observation(source_project_id="new")])
    save_run(database, [observation(source_project_id="false-opening")], "failed")
    assert (
        fetch_rows(database, "SELECT notification_id FROM dbo.project_notifications")
        == []
    )
    assert search_projects(database) == []


def test_delivery_failures_retry_without_resending_success(
    database: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A safe failure record survives a retry; delivered events stay delivered."""
    save_run(database, [observation(application_status="unknown")])
    save_run(database, [observation()])
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "fake-channel")
    post = Mock(side_effect=requests.ConnectionError("private-token"))
    monkeypatch.setattr("project_notifications.requests.post", post)
    deliver_project_alerts(database)
    assert fetch_rows(
        database,
        "SELECT attempts, last_error, delivered_at FROM dbo.project_notifications",
    ) == [(1, "ConnectionError", None)]
    post.side_effect = None
    post.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    deliver_project_alerts(database)
    deliver_project_alerts(database)
    assert post.call_count == 2  # noqa: PLR2004
    assert fetch_rows(
        database,
        "SELECT attempts, last_error, telegram_message_id "
        "FROM dbo.project_notifications "
        "WHERE delivered_at IS NOT NULL",
    ) == [(2, "ConnectionError", 123)]


def test_delivery_without_configuration_keeps_pending_event(
    database: Connection,
) -> None:
    """An unconfigured destination neither drops an event nor contacts Telegram."""
    save_run(database, [])
    save_run(database, [observation()])
    deliver_project_alerts(database)
    assert fetch_rows(database, "SELECT attempts FROM dbo.project_notifications") == [
        (0,)
    ]


def test_daily_digest_batches_projects_and_defers_same_day_new_alerts(
    database: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQL records one shared delivery and holds later alerts until tomorrow."""
    save_run(database, [])
    projects = [
        observation(),
        observation(source_project_id="second", name="Second project"),
    ]
    save_run(database, projects)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "fake-channel")
    post = Mock()
    post.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    monkeypatch.setattr("telegram_alerts.requests.post", post)

    deliver_project_alerts(database)

    post.assert_called_once()
    assert "Projek Rumah Contoh" in post.call_args.kwargs["json"]["text"]
    assert "Second project" in post.call_args.kwargs["json"]["text"]
    assert fetch_rows(
        database,
        "SELECT attempts, telegram_message_id FROM dbo.project_notifications "
        "WHERE delivered_at IS NOT NULL ORDER BY notification_id",
    ) == [(1, 123), (1, 123)]
    save_run(
        database,
        [*projects, observation(source_project_id="third", name="Third project")],
    )

    deliver_project_alerts(database)

    post.assert_called_once()
    assert fetch_rows(
        database,
        "SELECT attempts FROM dbo.project_notifications WHERE delivered_at IS NULL",
    ) == [(0,)]
    with database.cursor() as cursor:
        cursor.execute(
            "UPDATE dbo.project_notifications SET delivered_at = "
            "DATEADD(day, -1, delivered_at) WHERE delivered_at IS NOT NULL"
        )
    database.commit()

    deliver_project_alerts(database)

    assert post.call_count == 2  # noqa: PLR2004
    assert "Third project" in post.call_args.kwargs["json"]["text"]
    assert "Second project" not in post.call_args.kwargs["json"]["text"]
    assert fetch_rows(
        database,
        "SELECT attempts FROM dbo.project_notifications ORDER BY notification_id",
    ) == [(1,), (1,), (1,)]


@pytest.mark.parametrize("failed_category", [None, "opening", "update"])
def test_daily_categories_send_separately_and_retry_independently(
    database: Connection,
    monkeypatch: pytest.MonkeyPatch,
    failed_category: str | None,
) -> None:
    """Openings and changes have separate digests and durable daily limits."""
    save_run(database, [])
    save_run(database, [observation()])
    save_run(database, [observation(price_min=Decimal(160000))])
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "fake-channel")
    accepted = Mock()
    accepted.json.return_value = {"ok": True, "result": {"message_id": 123}}
    post = Mock(
        side_effect=[
            requests.ConnectionError("private-token")
            if failed_category == category
            else accepted
            for category in ("opening", "update")
        ]
    )
    monkeypatch.setattr("telegram_alerts.requests.post", post)

    deliver_project_alerts(database)

    assert post.call_count == 2  # noqa: PLR2004
    opening_message = post.call_args_list[0].kwargs["json"]["text"]
    update_message = post.call_args_list[1].kwargs["json"]["text"]
    assert "🏡 New Projects" in opening_message
    assert "Open project updated" not in opening_message
    assert "🔔 Open Project Updates" in update_message
    assert "New Project" not in update_message
    assert "150000.00 → 160000" in update_message
    post.side_effect = None
    post.return_value = accepted

    deliver_project_alerts(database)
    deliver_project_alerts(database)

    assert post.call_count == (2 if failed_category is None else 3)
    if failed_category:
        heading = (
            "🏡 New Projects"
            if failed_category == "opening"
            else "🔔 Open Project Updates"
        )
        assert heading in post.call_args.kwargs["json"]["text"]
    assert fetch_rows(
        database,
        "SELECT alert_type, attempts FROM dbo.project_notifications "
        "WHERE delivered_at IS NOT NULL ORDER BY notification_id",
    ) == [
        (category, 2 if category == failed_category else 1)
        for category in ("opening", "update")
    ]
    save_run(
        database,
        [
            observation(price_min=Decimal(170000)),
            observation(source_project_id="second"),
        ],
    )

    deliver_project_alerts(database)

    assert post.call_count == (2 if failed_category is None else 3)
    assert fetch_rows(
        database,
        "SELECT alert_type, attempts FROM dbo.project_notifications "
        "WHERE delivered_at IS NULL ORDER BY notification_id",
    ) == [("update", 0), ("opening", 0)]


@pytest.mark.parametrize(
    ("token", "expected_attempts", "expected_error"),
    [
        ("test-token", 1, None),
        ("unavailable-token", 2, "HTTPError"),
        ("rejected-token", 2, "HTTPError"),
    ],
)
def test_telegram_simulation_delivery(
    database: Connection,
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    expected_attempts: int,
    expected_error: str | None,
) -> None:
    """Exercise real HTTP delivery and deduplication against a Postman simulation."""
    base_url = os.environ.get("TELEGRAM_SIMULATION_URL")
    if base_url is None:
        pytest.skip(
            "Start the Telegram Postman simulation and set TELEGRAM_SIMULATION_URL"
        )
    monkeypatch.setattr("telegram_alerts.TELEGRAM_API", base_url)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", token)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "test-channel")
    save_run(database, [])
    save_run(database, [observation()])
    save_run(database, [observation(price_min=Decimal(160000))])
    deliver_project_alerts(database)
    deliver_project_alerts(database)
    assert (
        fetch_rows(
            database,
            "SELECT attempts, last_error, "
            "CASE WHEN delivered_at IS NULL THEN 0 ELSE 1 END "
            "FROM dbo.project_notifications",
        )
        == [(expected_attempts, expected_error, int(expected_error is None))] * 2
    )


@pytest.mark.parametrize(
    ("token", "expected_attempts", "expected_error"),
    [
        ("test-token", 1, None),
        ("unavailable-token", 2, "HTTPError"),
        ("rejected-token", 2, "HTTPError"),
    ],
)
@pytest.mark.parametrize("status", ["success", "partial"])
def test_quiet_day_simulation_retry_and_daily_limit(  # noqa: PLR0913 - delivery scenarios
    database: Connection,
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    expected_attempts: int,
    expected_error: str | None,
    status: str,
) -> None:
    """Real HTTP and SQL preserve quiet-day retries and limits across fresh reports."""
    base_url = os.environ.get("TELEGRAM_SIMULATION_URL")
    if base_url is None:
        pytest.skip("Start the Telegram Postman simulation")
    monkeypatch.setattr("telegram_alerts.TELEGRAM_API", base_url)
    monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", token)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "test-channel")
    collections = [
        ("official_portal", status, []),
        ("unavailable_portal", "failed", []),
    ]
    report = RunReport(collections=collections)

    deliver_project_alerts(database, report)

    assert report.quiet_day_delivery == (expected_error or "delivered")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "test-token")
    deliver_project_alerts(database, RunReport(collections=collections))
    repeated = RunReport(collections=collections)
    deliver_project_alerts(database, repeated)
    assert repeated.quiet_day_delivery is None
    assert fetch_rows(
        database,
        "SELECT attempts, last_error, telegram_message_id, "
        "CASE WHEN delivered_at IS NULL THEN 0 ELSE 1 END "
        "FROM dbo.subscriber_daily_checks",
    ) == [
        (
            expected_attempts,
            expected_error,
            123,
            1,
        )
    ]

    tomorrow = datetime.now(UTC) + timedelta(days=1)
    monkeypatch.setattr(
        "project_notifications.datetime", Mock(now=Mock(return_value=tomorrow))
    )
    following_day = RunReport(collections=collections)
    deliver_project_alerts(database, following_day)
    assert following_day.quiet_day_delivery == "delivered"
    assert (
        len(fetch_rows(database, "SELECT report_date FROM dbo.subscriber_daily_checks"))
        == 2  # noqa: PLR2004 - one check on each Malaysia day
    )


@pytest.mark.parametrize("delivered", [False, True])
def test_project_alerts_suppress_quiet_day_message(
    database: Connection, monkeypatch: pytest.MonkeyPatch, *, delivered: bool
) -> None:
    """Neither pending failures nor today's delivered alerts are a quiet day."""
    save_run(database, [])
    save_run(database, [observation()])
    monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "fake-channel")
    response = Mock()
    response.json.return_value = {"ok": True, "result": {"message_id": 123}}
    sender = Mock(return_value=response)
    if not delivered:
        sender.side_effect = requests.ConnectionError("private-token")
    monkeypatch.setattr("telegram_alerts.requests.post", sender)
    report = RunReport(collections=[("official_portal", "success", [])])

    deliver_project_alerts(database, report)

    sender.assert_called_once()
    assert report.quiet_day_delivery is None
    assert (
        fetch_rows(database, "SELECT report_date FROM dbo.subscriber_daily_checks")
        == []
    )
