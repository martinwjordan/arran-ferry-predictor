"""A notice that cancels a whole route, from the real one of 23 to 28 December 2026 (Caledonian Isles off until
2 January). The page kept showing Ardrossan sailings at about 70% because the notice named no sailing times."""

from datetime import date, datetime, timedelta, timezone

import pytest

from ferrypredictor import checks, parse
from ferrypredictor.collect import NOTICE_SCHEMA, SAILING_SCHEMA, sailing_key
from ferrypredictor.health import update_health
from ferrypredictor.storage import append_rows, read_dataset

UTC = timezone.utc
NOW = datetime(2026, 12, 28, 16, 27, tzinfo=UTC)
ISSUED = datetime(2026, 12, 28, 5, 20, tzinfo=UTC)
ALL_OFF = ("Due to the ongoing technical issue affecting MV Caledonian Isles' seawater cooling system, "
           "all Ardrossan–Brodick sailings are **cancelled.**\r\n\r\n**From Sunday 3 January**\r\n\r\n"
           "MV Isle of Arran is expected to operate the Ardrossan–Brodick service.")


def row(day, hhmm="12:30", route="003", origin="Ardrossan", change="new", observed=datetime(2026, 12, 20, tzinfo=UTC)):
    dep = datetime(day.year, day.month, day.day, int(hhmm[:2]), int(hhmm[3:]), tzinfo=UTC)
    return {"sailing_id": 1, "route_code": route, "change_type": change, "observed_at": observed, "sailing_date": day,
            "origin": origin, "destination": "Brodick", "departure_at": dep, "arrival_at": dep + timedelta(minutes=55),
            "rescheduled_departure_at": None, "rescheduled_arrival_at": None, "status": "SCHEDULED",
            "sailing_key": sailing_key(route, origin, dep)}


def notice(title="Until Saturday 2 January", detail=ALL_OFF, route="003", updated=ISSUED):
    return {"notice_id": "n", "route_code": route, "updated_at": updated, "first_seen_at": updated, "notice_type": "SAILING",
            "sub_status": "ALL_SAILINGS_CANCELLED", "reason": "technical", "reason_raw": "Technical", "title": title,
            "detail": detail, "start_at": None, "end_at": datetime(2027, 2, 3, tzinfo=UTC), "next_review_at": None, "is_active": True}


DAYS = [date(2026, 12, 22) + timedelta(days=i) for i in range(14)]


def cancelled(n, rows):
    events, _ = parse.parse_notice(n, parse.build_timetable(rows), NOW)
    assert {e["event_type"] for e in events} <= {"cancelled"}
    return sorted((e["sailing_date"], e["departure_local"]) for e in events)


@pytest.mark.parametrize("title, first, last", [
    ("Until Saturday 2 January", date(2026, 12, 28), date(2027, 1, 2)),
    ("Wednesday 23 December - Saturday 2 January", date(2026, 12, 23), date(2027, 1, 2)),
    ("Wednesday 23 December ", date(2026, 12, 23), date(2026, 12, 23)),
])
def test_covers_the_dates_in_the_title_and_no_more(title, first, last):
    got = cancelled(notice(title), [row(d) for d in DAYS] + [row(d, route="301", origin="Troon") for d in DAYS])
    assert got == [(d, "12:30") for d in DAYS if first <= d <= last]


def test_remainder_of_the_day_leaves_sailings_already_gone():
    d = date(2026, 12, 23)
    n = notice("Wednesday 23 December", "all sailings are **cancelled** for the remainder of the day.", "301",
               datetime(2026, 12, 23, 10, 48, tzinfo=UTC))
    assert cancelled(n, [row(d, t, "301", "Troon") for t in ("10:15", "14:10", "18:10")]) == [(d, "14:10"), (d, "18:10")]


@pytest.mark.parametrize("detail", [
    "all further sailings following the 10:15 today are **cancelled.**",
    "sailings after the 11:20 arrival Brodick are **cancelled.**",
    "the following sailings are cancelled:",
    "all sailings are liable to disruption or cancellation at short notice.",
    "all Troon–Brodick sailings are cancelled.",
])
def test_partial_wording_is_not_a_whole_route_cancellation(detail):
    events, _ = parse.parse_notice(notice(detail=detail), parse.build_timetable([row(d) for d in DAYS]), NOW)
    assert not [e for e in events if e["event_type"] == "cancelled"]


def _store(tmp_path, days):
    data, site = tmp_path / "data", tmp_path / "site"
    append_rows(data / "sailings", [row(d) for d in days] + [row(d, route="301", origin="Troon") for d in DAYS], SAILING_SCHEMA, NOW)
    append_rows(data / "notices", [notice()], NOTICE_SCHEMA, NOW)
    return data, site


def test_days_that_join_the_timetable_later_are_covered_once(tmp_path):
    data, site = _store(tmp_path, DAYS[:8])
    parse.run_parse(NOW, data, site)
    append_rows(data / "sailings", [row(d) for d in DAYS[8:]], SAILING_SCHEMA, NOW + timedelta(minutes=20))
    for k in (20, 40):
        parse.run_parse(NOW + timedelta(minutes=k), data, site)
    got = [e["sailing_date"] for e in read_dataset(data / "events", parse.EVENT_SCHEMA).to_pylist()]
    assert sorted(got) == [d for d in DAYS if date(2026, 12, 28) <= d <= date(2027, 1, 2)]


def test_a_stood_down_route_dropped_from_the_feed_is_cancelled_and_not_a_data_fault(tmp_path):
    data, site = _store(tmp_path, DAYS)
    gone = [row(d, change="removed", observed=NOW - timedelta(days=1)) for d in DAYS if d >= date(2026, 12, 28)]
    append_rows(data / "sailings", gone, SAILING_SCHEMA, NOW)
    update_health(site, "collect", NOW, details={"sailings_feed_empty": ["003"]})
    ids = lambda: {c["id"] for c in checks.sanity(NOW, data, site)["checks"]}
    assert {"feed_empty", "timetable_003"} <= ids()  # no notice read yet: still a fault
    parse.run_parse(NOW, data, site)
    assert not {"feed_empty", "timetable_003", "mass_removal_003"} & ids()
    events = read_dataset(data / "events", parse.EVENT_SCHEMA).to_pylist()
    tt = checks.timetable(read_dataset(data / "sailings", SAILING_SCHEMA).to_pylist(), events)
    assert all(s.removal_confirmed for s in tt if s.removed and s.date <= date(2027, 1, 2))
