"""Self-healing (28 December 2026): CalMac's status had said "all sailings cancelled" for five days, and the parser had
flagged the sentence 17 times, while the page kept showing chances. Holds, unread-notice alerts and relabelling."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from test_whole_route import DAYS, notice, row

from ferrypredictor import checks, labels, parse, predict, site
from ferrypredictor.collect import NOTICE_SCHEMA, ROUTE_STATUS_SCHEMA, SAILING_SCHEMA
from ferrypredictor.health import update_health
from ferrypredictor.storage import append_rows, load_state, read_dataset, save_state

UTC = timezone.utc
NOW = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
TODAY = date(2026, 12, 28)
UNREADABLE = "Owing to a fault, every crossing is cancelled for now."


def status(route="003", value="ALL_SAILINGS_CANCELLED", at=NOW - timedelta(hours=2)):
    return {"route_code": route, "observed_at": at, "status": value, "effective_status": value, "vessels": "MV Caledonian Isles"}


def held(tt_rows, notices=(), statuses=(), events=()):
    return checks.holds(NOW, checks.timetable(tt_rows, list(events)), list(notices), list(statuses), list(events))


def test_notice_we_cannot_read_holds_the_dates_in_its_title_on_its_own_route():
    rows = [row(d) for d in DAYS] + [row(d, route="301", origin="Troon") for d in DAYS]
    got = held(rows, [notice(detail=UNREADABLE)])
    assert sorted(got) == sorted(row(d)["sailing_key"] for d in DAYS if TODAY <= d <= date(2027, 1, 2))
    assert set(got.values()) == {"all_cancelled"}


def test_bare_route_status_holds_today_only_and_ends_when_the_status_clears():
    rows = [row(d) for d in DAYS]
    assert list(held(rows, statuses=[status()])) == [row(TODAY)["sailing_key"]]
    assert not held(rows, statuses=[status(), status(value="NORMAL", at=NOW - timedelta(minutes=20))])


def test_nothing_is_held_once_the_notice_is_read():
    rows = [row(d) for d in DAYS]
    n = notice()
    events, _ = parse.parse_notice(n, parse.build_timetable(rows), NOW)
    assert not held(rows, [n], [status()], events)


def test_single_drop_from_a_working_feed_is_held_but_a_mass_drop_is_not():
    rows = [row(d) for d in DAYS]
    gone = [row(d, change="removed", observed=NOW - timedelta(hours=1)) for d in DAYS if d > TODAY]
    assert held(rows + gone[:1]) == {gone[0]["sailing_key"]: "dropped"}
    assert not held(rows + gone)


def _store(tmp_path, notices, rows=None, collect=None):
    data, out = tmp_path / "data", tmp_path / "site"
    rows = rows or [row(d) for d in DAYS] + [row(d, route="301", origin="Troon") for d in DAYS]
    append_rows(data / "sailings", rows, SAILING_SCHEMA, NOW)
    append_rows(data / "notices", notices, NOTICE_SCHEMA, NOW)
    update_health(out, "collect", NOW, details=collect or {})
    parse.run_parse(NOW, data, out)
    out.mkdir(exist_ok=True)
    (out / "predictions.json").write_text(json.dumps({"generated_at": NOW.isoformat(), "runs": {}, "sailings": []}))
    return data, out


def test_unread_notice_fails_the_gate_without_quarantining_and_opens_one_issue_after_two_runs(tmp_path):
    data, out = _store(tmp_path, [notice(detail=UNREADABLE)])
    got = checks.sanity(NOW, data, out)
    assert {c["id"] for c in got["checks"]} == {"calmac_all_cancelled_003", "unread_003"}
    assert got["status"] == "fail" and not got["quarantine_open"]
    assert load_state(data / "state" / checks.QUARANTINE_STATE, []) == []
    assert json.loads((out / "predictions.json").read_text())["sanity"]["status"] == "fail"  # Home Assistant's alert
    assert checks.gate(out, data, NOW) == "hold"
    later = NOW + timedelta(minutes=20)
    update_health(out, "collect", later, details={})
    checks.sanity(later, data, out)
    assert checks.gate(out, data, later) == "open"


@pytest.mark.parametrize("sentence, unread", [
    ("Sailings after the 11:20 arrival Brodick are **cancelled.**", True),
    ("It is highly likely all sailings after 09:45 will be disrupted or cancelled at short notice.", False),
    ("The 14:10 departing Troon will operate a load and go service.", False),
])
def test_only_unread_cancellations_alert(tmp_path, sentence, unread):
    n = {**notice(detail=sentence), "sub_status": "DISRUPTIONS"}
    data, _ = _store(tmp_path, [n])
    rows = read_dataset(data / "unparsed", parse.UNPARSED_SCHEMA).to_pylist()
    assert rows if unread else True
    assert bool(checks.unread_cancellations(rows, site.active_versions([n], NOW))) is unread
    assert not checks.unread_cancellations(rows, {})  # the notice has gone


def test_cancellation_list_with_several_times_on_a_line():
    """17 December 2026: the 16:40 and 19:20 were dropped without a flag, and the 18:00 after them wasn't read."""
    d = date(2026, 12, 17)
    n = notice("Thursday 17 December", "the following sailings have been **cancelled** :\r\n\r\n**Depart** Brodick - 16:40 and 19:20\r\n\r\n"
               "**Depart** Ardrossan - 18:00\r\n", updated=datetime(2026, 12, 17, 16, 4, tzinfo=UTC))
    rows = [row(d, t, origin="Brodick") for t in ("13:55", "16:40", "19:20")] + [row(d, "18:00")]
    events, unparsed = parse.parse_notice(n, parse.build_timetable(rows), NOW)
    assert sorted(e["departure_local"] for e in events) == ["16:40", "18:00", "19:20"] and not unparsed
    odd = {**n, "detail": n["detail"].replace("16:40 and 19:20", "all after lunch")}
    _, unparsed = parse.parse_notice(odd, parse.build_timetable(rows), NOW)
    assert [u["why"] for u in unparsed] == [parse.UNREAD_LIST_LINE]


def test_page_and_home_assistant_show_no_chance_for_a_held_sailing(tmp_path):
    data, out = _store(tmp_path, [notice(detail=UNREADABLE)])
    key = row(TODAY)["sailing_key"]
    (out / "predictions.json").write_text(json.dumps({"generated_at": NOW.isoformat(), "sailings": [
        {"key": key, "p_runs": 0.7, "show": "percent", "band": "Uncertain", "lead_day": 1, "p_weather": 0.2, "p_non_weather": 0.1}]}))
    shown = {s["key"]: s for d in site.build(NOW, data, out)["days"] for s in d["sailings"]}[key]
    assert shown["hold"] == "all_cancelled" and shown["chance"] is None
    s = {"route": "003", "from": "Ardrossan", "to": "Brodick", "departed": False, "date": "2026-12-28", "depart": "12:30", "vessel": "X",
         "p_runs": None, "show": "percent", "band": None, "calmac": None, "hold": "all_cancelled"}
    assert predict.next_by_direction([s])[0]["sailings"][0]["calmac"] == "check CalMac"


def test_quarantine_covers_only_the_routes_at_fault(tmp_path):
    old = ("CalMac's timetable feed is returning no sailings ({}); showing the last known timetable.")
    base = {"start": "2026-12-24T07:48:00+00:00", "end": "2026-12-28T16:44:00+00:00"}
    save_state(tmp_path / "state" / checks.QUARANTINE_STATE, [
        {**base, "reason": old.format("Ardrossan to Brodick")}, {**base, "reason": old.format("Ardrossan to Brodick, Troon to Brodick")},
        {**base, "reason": "something else"}])
    one, both, unknown = [w for w in checks.quarantine_windows(tmp_path) if w["start"].month == 12]
    assert (one["routes"], both["routes"], unknown["routes"]) == (["003"], ["003", "301"], None)
    t = datetime(2026, 12, 25, tzinfo=UTC)
    assert checks.quarantined(t, [one], "003") and not checks.quarantined(t, [one], "301")
    assert checks.quarantined(t, [unknown], "301") and checks.quarantined(t, [one])


def test_new_window_when_the_routes_at_fault_change(tmp_path):
    for i, routes in enumerate((["003"], ["003"], None)):
        w = checks._update_quarantine(tmp_path, NOW + timedelta(minutes=20 * i), "fail", "x", routes)
    assert [(x["routes"], x["end"] is None) for x in w] == [(["003"], False), (None, True)]


def test_settled_days_are_relabelled_when_a_fault_window_closes_or_the_parser_improves(tmp_path, monkeypatch):
    data, out = tmp_path / "data", tmp_path / "site"
    append_rows(data / "sailings", [row(d, observed=datetime(2026, 12, 20, tzinfo=UTC)) for d in DAYS], SAILING_SCHEMA, NOW)
    run = lambda minutes: labels.run_labels(NOW + timedelta(minutes=minutes), data, out)
    count = lambda: sum(r["exclusion"] == "data_fault" for r in labels.read_live_labels(data))
    assert run(0)["days_labelled"] and not run(20)["days_labelled"] and count() == 0
    save_state(data / "state" / checks.QUARANTINE_STATE, [
        {"start": "2026-12-24T07:48:00+00:00", "end": "2026-12-25T00:00:00+00:00", "reason": "x", "routes": ["003"]}])
    assert run(40)["days_labelled"] and count() == 1
    monkeypatch.setattr(labels, "PARSER_VERSION", parse.PARSER_VERSION + 1)
    assert run(60)["days_labelled"] and not run(80)["days_labelled"]


def test_day_calmac_called_off_is_not_labelled_operated(tmp_path):
    data, out = tmp_path / "data", tmp_path / "site"
    append_rows(data / "sailings", [row(d) for d in DAYS], SAILING_SCHEMA, NOW)
    d = date(2026, 12, 24)
    append_rows(data / "route_status", [status(at=datetime(2026, 12, 24, 9, tzinfo=UTC)),
                                        status(value="NORMAL", at=datetime(2026, 12, 24, 20, tzinfo=UTC))], ROUTE_STATUS_SCHEMA, NOW)
    labels.run_labels(NOW, data, out)
    got = {r["sailing_date"]: r for r in labels.read_live_labels(data)}
    assert got[d]["exclusion"] == "calmac_disagrees" and not got[d]["train"]
    assert got[d + timedelta(days=1)]["exclusion"] is None


def test_predictions_after_the_cancelling_notice_are_not_scored():
    import pandas as pd

    from ferrypredictor.score import cancelled_since

    ev = lambda key, t: {"parser_version": 4, "event_type": "cancelled", "sailing_key": key, "notice_updated_at": t}
    lab = pd.DataFrame([{"sailing_key": "a", "label": "cancelled_unknown", "confidence": "notice"},
                        {"sailing_key": "b", "label": "operated", "confidence": "notice"}])
    assert cancelled_since([ev("a", NOW), ev("a", NOW - timedelta(days=1)), ev("b", NOW)], lab) == {"a": NOW - timedelta(days=1)}


def test_collect_checks_out_what_the_alerts_read():
    from ferrypredictor.config import REPO_ROOT

    assert "data/unparsed" in (REPO_ROOT / ".github/workflows/collect.yml").read_text()
