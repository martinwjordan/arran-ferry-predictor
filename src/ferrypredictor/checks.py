"""Checks and balances: no single source is believed on its own, and bad data never reaches the model.

Written after 26 November 2026. At 14:47 CalMac's API started returning no sailings for any route or date,
while route status and notices still came through. The collector logged every future sailing as removed,
predict showed them all at 0%, the page and the TV showed every sailing cancelled, and none of it was true:
CalMac had cancelled one sailing (Friday's 07:00 from Ardrossan). Three layers stop that happening again.

1. Corroboration. A sailing dropping out of CalMac's timetable feed is a cancellation only if CalMac's
   notices back it up: the parser has a cancelled, diverted or at-risk event for that sailing. Removals that
   come in a mass batch (12 or more sailings, or 3 or more days, on one route in one poll) are not
   confirmed unless a notice cancels the sailing outright (28 December 2026: Caledonian Isles off until
   2 January, route dropped from the feed). A warning alone is not enough: CalMac cancels sailings, it doesn't empty days in bulk without a timetable
   change. An unconfirmed removal is shown as "missing from CalMac's feed", keeps its forecast chance,
   and is neither trained on nor scored. (The collector itself treats an empty route as a feed gap.)

2. Sanity gate (run after predict). Checks the feed, the timetable, the predictions, the forecasts and the
   livestock wording against simple invariants. Writes site/sanity.json; the page and Home Assistant show a
   "data problem" banner on a failure; two failing runs in a row open one `data-problem` GitHub issue,
   which closes when the checks pass. The run itself doesn't fail (see gate()).

   Two checks fail without a quarantine, because the data is sound and only our reading of it is in doubt:
   a hold (below) and a live CalMac sentence about cancellations that the parser couldn't read.

   Holds. When CalMac's own sources disagree with the page, the sailing's chance is withheld and the page
   says to check CalMac: the route status or a live notice says all sailings are cancelled but this one
   isn't marked cancelled, or it has dropped out of a working feed with no notice (a mass drop is still a
   feed fault, and keeps its chance). A hold only ever hides a chance; it never raises one.

3. Quarantine. While the gate is failing, the window is recorded (data/state/quarantine.json), and windows can
   be added by hand (config/quarantine.yaml). Sailings due in a quarantine window, and removals or predictions
   made in one, are left out of labels for training and out of the scorecard. A window covers only the routes
   whose data failed, and an outcome CalMac's own notice confirms counts even inside one.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from . import cargo, parse
from .config import config_dir
from .health import update_health
from .parse import UK, Sailing
from .storage import load_state, save_state

MASS_COUNT = 12
MASS_DAYS = 3
CORROBORATING = {"cancelled", "at_risk", "at_risk_diversion", "diverted"}
COLLECT_STALE = timedelta(minutes=70)
PREDICT_STALE = timedelta(minutes=90)
FORECAST_WARN, FORECAST_FAIL = timedelta(hours=18), timedelta(hours=36)
RANK = {"ok": 0, "warn": 1, "fail": 2}
QUARANTINE_STATE = "quarantine.json"
ALL_OFF = "ALL_SAILINGS_CANCELLED"
MAYBE_RE = re.compile(r"\b(?:likely|may|might|could|liable|risk|if)\b", re.I)  # a warning, not a cancellation


# 1. Corroboration -------------------------------------------------------------------------------------------

def newest_events(events: list[dict]) -> list[dict]:
    if not events:
        return []
    newest = max(e["parser_version"] for e in events)
    return [e for e in events if e["parser_version"] == newest]


def mass_batches(timetable: list[Sailing]) -> dict[tuple[str, datetime], int]:
    """(route, removed_at) -> count, for removals that came in a suspiciously large batch."""
    groups: dict[tuple[str, datetime], list[Sailing]] = {}
    for s in timetable:
        if s.removed and s.removed_at is not None:
            groups.setdefault((s.route, s.removed_at), []).append(s)
    return {k: len(v) for k, v in groups.items() if len(v) >= MASS_COUNT or len({s.date for s in v}) >= MASS_DAYS}


def confirm_removals(timetable: list[Sailing], events: list[dict]) -> list[Sailing]:
    """Set removal_confirmed on each removed sailing: backed by a notice, and in a mass batch only if the notice cancels it."""
    newest = newest_events(events)
    backed = {e["sailing_key"] for e in newest if e.get("sailing_key") and e["event_type"] in CORROBORATING}
    cancelled = {e["sailing_key"] for e in newest if e.get("sailing_key") and e["event_type"] == "cancelled"}
    mass = mass_batches(timetable)
    return [replace(s, removal_confirmed=s.removed and s.key in backed
                    and ((s.route, s.removed_at) not in mass or s.key in cancelled))
            for s in timetable]


def timetable(sail_rows: list[dict], events: list[dict]) -> list[Sailing]:
    """parse.build_timetable, with each removal checked against the notices."""
    return confirm_removals(parse.build_timetable(sail_rows), events)


# 3. Quarantine ----------------------------------------------------------------------------------------------

def quarantine_windows(data_dir: Path) -> list[dict]:
    """Every quarantine window, by hand (config/quarantine.yaml) and automatic (failed sanity gate)."""
    import yaml

    out = []
    path = config_dir() / "quarantine.yaml"
    if path.exists():
        for w in (yaml.safe_load(path.read_text()) or {}).get("windows", []) or []:
            out.append({"start": _ts(w["start"]), "end": _ts(w.get("end")), "reason": w.get("reason", "by hand"),
                        "routes": w.get("routes")})
    for w in load_state(Path(data_dir) / "state" / QUARANTINE_STATE, []):
        out.append({"start": _ts(w["start"]), "end": _ts(w.get("end")), "reason": w.get("reason", "sanity gate"),
                    "routes": w["routes"] if "routes" in w else _routes_named(w.get("reason", ""))})
    return out


def _routes_named(reason: str) -> list[str] | None:
    """Routes for windows saved before 28 December 2026, which named them only in the reason. None means every route."""
    from .config import load_routes

    m = re.fullmatch(r"CalMac's timetable feed is returning no sailings \((.+?)\); showing the last known timetable\.", reason)
    if not m:
        return None
    codes = {r.name.replace(" - ", " to "): r.code for r in load_routes()}
    named = [codes.get(n.strip()) for n in m.group(1).split(",")]
    return None if None in named else named


def _ts(v) -> datetime | None:
    if v is None or isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v))


def quarantined(when: datetime | None, windows: list[dict], route: str | None = None) -> str | None:
    """The reason, if `when` falls in a quarantine window for this route (an open window runs to now)."""
    if when is None:
        return None
    for w in windows:
        if route is not None and w.get("routes") is not None and route not in w["routes"]:
            continue
        if w["start"] <= when and (w["end"] is None or when <= w["end"]):
            return w["reason"]
    return None


def _update_quarantine(data_dir: Path, now: datetime, status: str, reason: str, routes: list[str] | None = None) -> list[dict]:
    path = Path(data_dir) / "state" / QUARANTINE_STATE
    windows = load_state(path, [])
    open_w = windows[-1] if windows and windows[-1].get("end") is None else None
    if status == "fail" and open_w is not None and "routes" in open_w and open_w["routes"] != routes:
        open_w["end"], open_w = now.isoformat(), None  # a different set of routes: a new window
    if status == "fail" and open_w is None:
        windows.append({"start": now.isoformat(), "end": None, "reason": reason, "routes": routes})
    elif status != "fail" and open_w is not None:
        open_w["end"] = now.isoformat()
    save_state(path, windows)
    return windows


# 2. Sanity gate ---------------------------------------------------------------------------------------------

def _check(out: list, cid: str, status: str, message: str, routes: list[str] | None = None, quarantine: bool = True) -> None:
    c = {"id": cid, "status": status, "message": message}
    if routes is not None:
        c["routes"] = routes
    if not quarantine:
        c["quarantine"] = False
    out.append(c)


def _departure(s: Sailing) -> datetime:
    return datetime.fromisoformat(s.key.split("|")[2])


def _as_known(notices: list[dict], now: datetime) -> list[dict]:
    """Notice versions we had logged by `now`, so a past moment can be judged on what was known then."""
    return [n for n in notices if n.get("first_seen_at") is None or n["first_seen_at"] <= now]


def holds(now: datetime, tt: list[Sailing], notices: list[dict], status_rows: list[dict], events: list[dict]) -> dict[str, str]:
    """Sailings still to go whose chance shouldn't be shown, because CalMac's sources disagree with it.

    "all_cancelled": CalMac's route status or a live notice says every sailing is off, and we don't have this one
    as cancelled. A notice covers the dates in its title; a bare route status covers today.
    "dropped": it left a working feed with no notice behind it. Mass drops are feed faults and are not held.
    """
    from .site import active_versions, current_events

    live = active_versions(_as_known(notices, now), now)
    said = current_events(events, live)
    today = now.astimezone(UK).date()
    latest: dict[str, dict] = {}
    for r in status_rows:
        if r["observed_at"] <= now and (r["route_code"] not in latest or r["observed_at"] > latest[r["route_code"]]["observed_at"]):
            latest[r["route_code"]] = r
    off: dict[str, list[tuple]] = {}
    for n in live.values():
        if n.get("sub_status") == ALL_OFF:
            ref = (n.get("updated_at") or n["first_seen_at"]).astimezone(UK).date()
            off.setdefault(n["route_code"], []).append(parse.title_range(n.get("title") or "", ref) or (today, today))
    for code, r in latest.items():
        if r.get("status") == ALL_OFF and code not in off:
            off[code] = [(today, today)]
    mass = mass_batches(tt)
    out = {}
    for s in tt:
        if _departure(s) <= now or s.removal_confirmed or said.get(s.key, set()) & {"cancelled", "reinstated", "diverted"}:
            continue
        if any(a <= s.date <= b for a, b in off.get(s.route, [])):
            out[s.key] = "all_cancelled"
        elif s.removed and s.removed_at is not None and s.removed_at <= now and (s.route, s.removed_at) not in mass:
            out[s.key] = "dropped"
    return out


def unread_cancellations(unparsed: list[dict], live: dict[str, dict]) -> list[dict]:
    """Sentences in live notices that say something is cancelled and that the parser couldn't place."""
    if not unparsed:
        return []
    newest, seen, out = max(u["parser_version"] for u in unparsed), set(), []
    for u in unparsed:
        n = live.get(u["notice_id"])
        if u["parser_version"] != newest or not n or u["notice_updated_at"] != n["updated_at"]:
            continue
        text = u["sentence"]
        about = parse.CANCELLED_RE.search(text) and not MAYBE_RE.search(text)
        if (about or u["why"] == parse.UNREAD_LIST_LINE) and (u["route_code"], text) not in seen:
            seen.add((u["route_code"], text))
            out.append(u)
    return out


def sanity(now: datetime, data_dir: Path, site_dir: Path) -> dict:
    from .collect import NOTICE_SCHEMA, ROUTE_STATUS_SCHEMA, SAILING_SCHEMA
    from .site import active_versions, current_events
    from .storage import read_dataset

    from .config import load_routes

    data_dir, site_dir = Path(data_dir), Path(site_dir)
    checks: list[dict] = []
    routes = load_routes()
    name = {r.code: r.name.replace(" - ", " to ") for r in routes}
    health = {f.stem: json.loads(f.read_text()) for f in sorted((site_dir / "health").glob("*.json"))}

    events = read_dataset(data_dir / "events", parse.EVENT_SCHEMA).to_pylist()
    tt = timetable(read_dataset(data_dir / "sailings", SAILING_SCHEMA).to_pylist(), events)
    notices = read_dataset(data_dir / "notices", NOTICE_SCHEMA).to_pylist()
    live = active_versions(notices, now)
    said = current_events(events, live)
    # Routes CalMac has stood down: a live notice cancels every sailing we know of in the next three days.
    # No sailings in the feed is then what we'd expect, not a fault.
    soon_by_route = {r.code: [s for s in tt if s.route == r.code
                              and now < datetime.fromisoformat(s.key.split("|")[2]) < now + timedelta(days=3)] for r in routes}
    stood_down = {c for c, ss in soon_by_route.items() if ss and all("cancelled" in said.get(s.key, set()) for s in ss)}

    # Feed: the collector ran recently, and CalMac returned sailings for every route
    col = health.get("collect", {})
    last = _ts(col.get("last_success"))
    if last is None or now - last > COLLECT_STALE:
        _check(checks, "collect_fresh", "fail", f"CalMac hasn't been read since {last:%H:%M %d %b}." if last else "CalMac has never been read.")
    gaps = (col.get("details") or {}).get("sailings_feed_empty") or []
    gaps = [g for g in gaps if g not in stood_down]
    if gaps:
        _check(checks, "feed_empty", "fail", f"CalMac's timetable feed is returning no sailings "
               f"({', '.join(name.get(g, g) for g in gaps)}); showing the last known timetable.", routes=gaps)

    # Timetable: every route has sailings in the next three days, and no mass removals are recent
    today = now.astimezone(UK).date()
    for r in routes:
        alive = [s for s in soon_by_route[r.code] if not s.removed]
        if not alive and r.code not in stood_down:
            _check(checks, f"timetable_{r.code}", "fail", f"No sailings to come for {name[r.code]} in the next three days.", routes=[r.code])
    recent_mass = {k: n for k, n in mass_batches(tt).items() if now - k[1] < timedelta(hours=48)}
    for (route, at), n in recent_mass.items():
        if route in stood_down:
            continue
        _check(checks, f"mass_removal_{route}", "warn", f"CalMac's feed dropped {n} {name.get(route, route)} sailings at once at "
               f"{at.astimezone(UK):%H:%M %d %b}; not treated as cancellations unless notices say so.")

    # Our reading against CalMac's: route status and notices, and sentences about cancellations we couldn't read
    held = holds(now, tt, notices, read_dataset(data_dir / "route_status", ROUTE_STATUS_SCHEMA).to_pylist(), events)
    for r in routes:
        n = sum(1 for s in tt if s.route == r.code and held.get(s.key) == "all_cancelled")
        if n:
            _check(checks, f"calmac_all_cancelled_{r.code}", "fail", f"CalMac reports all {name[r.code]} sailings cancelled, but {n} "
                   f"aren't marked cancelled here. Their chances are hidden: check CalMac before travelling.", [r.code], quarantine=False)
    for u in unread_cancellations(read_dataset(data_dir / "unparsed", parse.UNPARSED_SCHEMA).to_pylist(), live):
        code = u["route_code"]
        _check(checks, f"unread_{code}", "fail", f'CalMac has a cancellation notice for {name.get(code, code)} that this page can\'t read: '
               f'"{u["sentence"][:200]}"', [code], quarantine=False)

    # Predictions: fresh, and nothing shown as cancelled without CalMac saying so
    pj = site_dir / "predictions.json"
    if pj.exists():
        p = json.loads(pj.read_text())
        gen = _ts(p.get("generated_at"))
        if gen is None or now - gen > PREDICT_STALE:
            _check(checks, "predict_fresh", "fail", "Chances haven't been worked out for over 90 minutes.")
        backed = {e["sailing_key"] for e in newest_events(events) if e["event_type"] == "cancelled"}
        removed_ok = {s.key for s in tt if s.removal_confirmed}
        days = {today.isoformat(), (today + timedelta(days=1)).isoformat()}
        soon = [s for s in p.get("sailings", []) if s.get("date") in days and not s.get("departed")]
        zero = [s for s in soon if s.get("calmac") == "cancelled"]
        unbacked = [s for s in zero if s["key"] not in backed and s["key"] not in removed_ok]
        if unbacked:
            _check(checks, "cancelled_unbacked", "fail", f"{len(unbacked)} sailings shown as cancelled without a CalMac notice.")
        if soon and len(zero) / len(soon) > 0.6 and len(zero) > len(backed & {s["key"] for s in zero}):
            _check(checks, "cancelled_share", "fail", f"{len(zero)} of {len(soon)} sailings today and tomorrow shown as cancelled.")
        runs = [_ts(v) for v in (p.get("runs") or {}).values() if v]
        if runs:
            age = now - max(runs)
            if age > FORECAST_FAIL:
                _check(checks, "forecast_fresh", "fail", f"The newest weather forecast is {age.total_seconds() / 3600:.0f} hours old.")
            elif age > FORECAST_WARN:
                _check(checks, "forecast_fresh", "warn", f"The newest weather forecast is {age.total_seconds() / 3600:.0f} hours old.")
    else:
        _check(checks, "predict_fresh", "fail", "No chances have been worked out yet.")

    # Livestock and timber: every sentence that mentions them is understood
    for n in live.values():
        for sentence in cargo._sentences(n.get("detail") or ""):
            if cargo.CARGO_RE.search(sentence) and cargo.classify(sentence) is None:
                _check(checks, "livestock_wording", "warn", f'Livestock/timber wording not understood ({name.get(n["route_code"], n["route_code"])}): "{sentence[:160]}"')

    status = max((c["status"] for c in checks), key=RANK.get, default="ok")
    faults = [c for c in checks if c["status"] == "fail" and c.get("quarantine", True)]
    scope = None if any(c.get("routes") is None for c in faults) else sorted({r for c in faults for r in c["routes"]})
    windows = _update_quarantine(data_dir, now, "fail" if faults else "ok",
                                 "; ".join(c["message"] for c in faults)[:300] or "sanity gate", scope)
    since = None
    if status == "fail":
        try:
            since = json.loads((site_dir / "sanity.json").read_text()).get("failing_since")
        except (OSError, ValueError):
            pass
        since = since or now.isoformat(timespec="seconds")
    out = {"checked_at": now.isoformat(timespec="seconds"), "status": status, "failing_since": since, "checks": checks,
           "quarantine_open": bool(windows and windows[-1].get("end") is None)}
    (site_dir / "sanity.json").write_text(json.dumps(out, indent=1))
    # Home Assistant reads predictions.json, so the verdict goes there too
    if pj.exists():
        p = json.loads(pj.read_text())
        p["sanity"] = {"status": status, "messages": [c["message"] for c in checks if c["status"] != "ok"][:5]}
        pj.write_text(json.dumps(p, indent=1, default=str))
    return out


def run_sanity(now: datetime, data_dir: Path, site_dir: Path) -> dict:
    out = sanity(now, data_dir, site_dir)
    update_health(site_dir, "sanity", now, details={"status": out["status"], "checks": len(out["checks"])})
    return {"status": out["status"], "problems": [c["message"] for c in out["checks"]]}


ALERT_AFTER = timedelta(minutes=15)  # two failing collect runs in a row (they run every 20 minutes)


def failing_since(site_dir: Path) -> datetime | None:
    try:
        return _ts(json.loads((Path(site_dir) / "sanity.json").read_text()).get("failing_since"))
    except (OSError, ValueError):
        return None


def gate(site_dir: Path, data_dir: Path, now: datetime) -> str:
    """The workflow's alert decision after the sanity check: "open", "close" or "hold".

    A data problem no longer fails the run: an outage at CalMac's end failed every 20-minute run and
    emailed M each time (26 to 27 November, 3 December). The banner and Home Assistant alert still go
    out from the first failing run; GitHub gets one `data-problem` issue per outage instead, opened once
    the gate has failed for two runs in a row ("open") and closed when it passes ("close").
    Failures are printed as warning annotations on the run.
    """
    path = Path(site_dir) / "sanity.json"
    if not path.exists():
        return "hold"
    out = json.loads(path.read_text())
    if out.get("status") != "fail":
        return "close"
    for c in out["checks"]:
        if c["status"] == "fail":
            print(f"::warning title=Data problem::{c['message']}")
    since = failing_since(site_dir)
    if since and now - since >= ALERT_AFTER:
        return "open"
    return "hold"
