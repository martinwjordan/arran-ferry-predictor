# One-week review, 30 November 2026

- **Window:** 23 November 18:00 to 30 November 10:25 UTC (160 hours).
- **Method:** unattended scheduled review. `add_repo` was not offered in this session; the repo was already attached with push access (pushing as martinwjwork). GitHub Actions run history through `gh api`; the `data` branch at commit `3645b27` (collect 10:07Z) read with pandas; the phone page and `sailings.json` fetched at about 10:30Z. `pytest -q`: 178 passed.
- **Choices made:** "issued" means the latest model run fetched 24 hours or more before departure. Outcomes for 24 to 28 November come from the live labels (labeller v3); for 23, 29 and 30 November from parsed notice events, plus four cancellations the parser missed (marked). Model chance is the model's own figure (before CalMac's word is applied).

## Summary

- **The parser silently missed four Troon cancellations today.** CalMac's 301 notice lists them as `**Depart** Brodick - 07:30, 12:05` and `**Depart** Troon - 10:15, 14:10`. The list regex accepts one time per line, so no event and no unparsed flag. The page shows three of them as "Missing from CalMac's feed (not confirmed)" at 22% to 37%, not cancelled. When 30 November settles (labels at about 00:07 UTC on 2 December, before the 11:17 UK retrain), the 07:30 from Brodick will be labelled `operated` (confidence `timetable`) and the other three `unknown`. Fix by the end of 1 December, or quarantine route 301 on 30 November.
- **Issue #1 (`pipeline-failure`, collect) is still open** although collect recovered at 07:47 on 27 November. While it stays open, `issue_on_repeated_failure.sh` will not raise a new collect alert.
- **A third of page deploys fail:** 145 of 435 `publish` runs (33%), every one at `deploy-pages` with "No artifacts named github-pages". The page still updated at least every 4 hours and was current at review time (built 10:08Z).
- **ECMWF runs arrive late or not at all.** The 53-minute timer never caught an ECMWF 9 km 00Z run (15 of 24 runs logged, 24 to 29 November). ECMWF 0.25 degree, a model input, was caught every run but one slot late (median 11.6 hours after initialisation, against about 7.5 hours possible).
- **Collection itself is sound.** 480 of 481 timer slots fired, 501 collect runs, every run committed data. The 24 failures on 27 November were the sanity gate working as designed during CalMac's empty-feed outage. Forecasts: 44 of 45 runs succeeded.

## Pipeline health

### Runs, 23 November 18:00 to 30 November 10:25 UTC

| Workflow | Expected | Runs | Success | Failure | Notes |
|---|---|---|---|---|---|
| collect | 481 timer slots (3 an hour) | 501 (480 timer, 2 manual, 19 GitHub schedule) | 476 | 25 | Median run 33 s, max 60 s, no queueing |
| forecast | 27 timer slots | 45 (27 timer, 4 manual, 14 GitHub schedule) | 44 | 1 | |
| publish | 1 per collect run since 24 Nov | 435 | 284 | 145 | 1 cancelled; 5 still "queued" since 24 Nov 15:54 to 16:47 |
| tests | on push | 27 | 27 | 0 | Last push 26 Nov |
| backfill | manual | 4 (23 Nov) | 4 | 0 | |
| ais | none (disabled) | 0 | | | Paused since 23 Nov |

GitHub's own cron now fires occasionally (19 collect, 14 forecast runs at odd times). The concurrency groups handled the overlaps.

### Failures

- **collect, 27 Nov 00:07 to 07:27 (24 runs):** the gate step failed on purpose: "CalMac's timetable feed is returning no sailings (Ardrossan to Brodick, Troon to Brodick); showing the last known timetable." Each run still committed and dispatched publish. The automatic quarantine window ran 00:07 to 07:47. Issue #1 opened at 00:47 and is still open.
- **collect, 25 Nov 15:57 (GitHub schedule run):** data pushed, then `gh workflow run publish.yml` got "HTTP 500" from GitHub's API. The 15:47 timer slot was the only one missed all week.
- **forecast, 29 Nov 00:53:** "ForecastError: ecmwf_ifs: network error: _ssl.c:994: The handshake operation timed out" after three attempts. Other models were written.
- **publish, 145 runs:** `actions/deploy-pages@v4`: "Found 0 artifact(s)" then "No artifacts named "github-pages" were found", about one second after `upload-pages-artifact` succeeded. Spread evenly over the week, including 10:27 today.

### Gaps

- **Longest gap between successful collects:** 8 h 00 min (26 Nov 23:47 to 27 Nov 07:47), all gate failures; data still landed every 20 minutes. Apart from that: 40 min (25 Nov 15:27 to 16:07, the missed slot).
- **Longest gap between successful page deploys since go-live:** 4 h 00 min (25 Nov 19:28 to 23:28); then 2 h 40 min (26 Nov 01:08 to 03:48).

### Health files (`site/health/`, as of 10:07Z)

| Job | Last success | Notes |
|---|---|---|
| collect | 30 Nov 10:07 | 1 notice, 1 route status row, 0 sailing changes; 113 sailings tracked |
| parse | 30 Nov 10:07 | parser v2; 1 version parsed, 1 at-risk event, 1 unparsed |
| predict | 30 Nov 10:07 | 76 sailings, all with a chance; GFS and ECMWF 0.25 00Z runs; model as of 1 Oct |
| labels | 30 Nov 10:07 | labeller v3; settled through 28 Nov |
| score | 30 Nov 10:07 | 77 labelled, 56 scored |
| sanity | 30 Nov 10:07 | ok, no checks raised |
| forecast | 30 Nov 09:10 | `last_error` from 29 Nov 00:53 (TLS timeout); shared grid cells below |
| archive | 30 Nov 09:10 | GFS and ECMWF 0.25 through 28 Nov |
| backfill | 23 Nov 20:25 | 175 of 175 chunks |
| ais | 23 Nov 12:45 | Still carries "AisError: aisstream connection failed" (job paused); the page's health block shows it |

### Forecast runs captured per day (UTC run hours)

| Day | ECMWF 9 km | ECMWF 0.25 | GFS | UK Met Office 2 km |
|---|---|---|---|---|
| 23 | 00, 06, 12, 18 | | | 08, 11, 13, 14, 15, 20, 23 |
| 24 | 06, 12, 18 | 06, 12, 18 | 06, 12, 18 | 02, 08, 10, 13, 14, 15, 20, 22 |
| 25 | 06, 12, 18 | 00, 06, 12, 18 | 00, 06, 12, 18 | 02, 08, 13, 14, 20 |
| 26 | 06, 18 | 00, 06, 12, 18 | 00, 06, 12, 18 | 02, 08, 12, 14, 20 |
| 27 | 06, 18 | 00, 06, 12, 18 | 00, 06, 12, 18 | 02, 08, 12, 14, 19 |
| 28 | 06, 12 | 00, 06, 12, 18 | 00, 06, 12, 18 | 02, 08, 11, 14, 19, 20 |
| 29 | 00, 06, 12 | 00, 06, 12, 18 | 00, 06, 12, 18 | 02, 08, 14, 20 |
| 30 (to 10:25) | 00 | 00 | 00 | 02 |

- **ECMWF 9 km:** 00Z and 12Z are not ready at 06:53 and 18:53 (6.9 hours after initialisation), and by the next slot the 06Z or 18Z run has replaced them. Since 24 Nov, 00Z was logged only on 29 and 30 Nov, both times by a stray GitHub schedule run (08:00 and 09:10). Not a model input, but it is the page's fallback wind.
- **ECMWF 0.25 degree (model input):** every run logged, but whenever the timer fetched it, it was one slot late: not ready at 6.9 hours, ready by 7.7 hours. Median 11.6 hours after initialisation when fetched; the earlier catches came from stray GitHub schedule runs.
- **GFS:** ready in time at every slot (median 6.9 hours). **UK Met Office 2 km:** hourly model, about 5 hours behind at each fetch, as expected.
- **Run time missing:** three fetches wrote ECMWF 9 km rows with a null `run_time` (25 Nov 02:50, 29 Nov 06:53, 30 Nov 06:53), apparently when the `meta.json` call failed. Lead hours for those rows are measured from fetch time.
- **Shared grid cells (beyond the expected ECMWF 9 km Ardrossan and mid-Ardrossan):** ECMWF 0.25 puts Ardrossan and Troon in one cell (55.50N 4.75W) and Brodick, mid-Ardrossan and mid-Troon in another (55.50N 5.00W, south of both routes). GFS puts mid-Ardrossan and mid-Troon in one cell (55.59N 4.92W). The archive uses the same cells, so training and live data agree, but neither model tells the two crossings apart.

## Data

### Notices

85 notice versions from 23 notices. SAILING notices: route 003, 6 notices and 40 versions; route 301, 5 notices and 33 versions. The rest are SERVICE (7 notices) and INFORMATION (5), one version each. In the table below, a notice whose reason changed between versions counts under each reason.

| Reason (normalised) | Notices | Versions |
|---|---|---|
| weather | 8 | 55 |
| weather / operational | 1 | 8 |
| operational | 2 | 6 |
| technical | 1 | 1 (the Saturday 28 Nov notice; relabelled operational two days later) |
| none | 13 | 15 |

"weather / operational" was CalMac's reason for "conditions in Ardrossan being unsuitable for overnight berthing" on 26 and 27 November.

### Sailings

| UK date | 003 | 301 | Note |
|---|---|---|---|
| Mon 23 to Fri 27 | 10 a day | 5 to 6 | 25 Nov route 301: 5 |
| Sat 28, Sun 29 | 9 | 5 | Weekend timetable |
| Mon 30 | 10 | 6 | |
| Tue 1 Dec | 10 | 3 | Only 07:30, 10:15 and 12:05 on route 301 since first seen on 24 Nov; no notice explains it |
| 2 to 7 Dec | 9 to 10 | 5 to 6 | |

- 468 sailing rows in all. Excluding the known false 16:02Z part of 23 November (118 new, 108 removed): 227 `new`, 15 `removed`, 0 `changed`. CalMac never used the rescheduled-time fields, even for the retimed 18:10 from Troon on 29 November ("will now depart at 17:00").
- Removals, all before departure: 24 Nov 07:47 (6, the diversion day); 26 Nov 07:27 (13:55 and 15:20 on 28 Nov, 55 hours ahead, the operational cancellations); 29 Nov 14:47 (19:20 that evening and 07:00 on 30 Nov); 30 Nov 07:47 (5: 003 08:20 and 09:45; 301 10:15, 12:05 and 14:10).
- Relief sailings first seen under 24 hours ahead: three on 24 Nov (Caledonian Isles on the Troon timetable).

### Route status changes

21 rows. Route 003 went to DISRUPTIONS on 23, 26, 27 and 29 Nov, with effective ALL_SAILINGS_CANCELLED at 19:47 on 29 Nov; NORMAL on 24 Nov 20:47 and 27 Nov 12:27. Route 301 effective ALL_SAILINGS_CANCELLED 19:07 to 20:07 on 23 Nov, DISRUPTIONS from 09:07 on 29 Nov to now. Vessel lists never changed: 003 "MV Caledonian Isles"; 301 "MV Alfred, MV Glen Sannox" (Glen Sannox still stale).

### Events (parser v2, 358 rows)

| Event | Route 003 rows | Route 301 rows | Distinct sailings |
|---|---|---|---|
| at_risk | 143 | 111 | 54 |
| at_risk_diversion | 6 | 0 | 6 |
| cancelled | 32 | 43 | 16 |
| diverted | 8 | 13 | 5 |
| review_at | 1 | 1 | |

232 of the 254 at-risk rows are day-level ("all sailings are at heightened risk").

**Coverage:** 37 of 53 distinct sailing-mentioning sentences fully resolved (70%); 75% counting 3 partly resolved. Per notice version: 131 of 187 (70%). The spec's alert threshold is 90%, and no coverage check exists yet. Coverage also misses lines the parser never flags, such as today's comma lists.

**Unresolved sentences** (verbatim, newest parser version; the three 24 Nov diversion-timetable entries, Troon 11:30, Brodick 13:20 and Troon 17:00, are left out because labeller v2 handles them):

1. The 19:00 sailing departing Brodick will operate to Ardrossan.
2. The vessel will resume service with the 16:40 sailing from Brodick.
3. Depart Brodick - 19:20 (timetable line without a recognised heading, 26 Nov)
4. Depart Ardrossan - 07:00 (same notice)
5. Service will resume with the 08:20 sailing departing Brodick.
6. Depart Troon - 10:00 (timetable line without a recognised heading, 28 Nov)
7. Depart Brodick - 11:50 (same notice)
8. There will be a review at approx.12:00 for the 13:40 departing Troon.
9. Depart Brodick 08:20 (timetable line without a recognised heading, 29 Nov)
10. Depart Ardrossan 09:45 (same notice)
11. Due to berthing constraints in Troon, the 18:10 departing Troon will now depart at 17:00.
12. There will be a review at approx. 09:30 in regards for a potential 11:05 sailing departing Brodick.
13. The 11:05 sailing from Brodick is scheduled to sail, however berthing is not guaranteed due to strong wind speeds.

Patterns: "approx." before a review time; retimes; "resume with" (implies earlier sailings cancelled); "berthing is not guaranteed" (at risk); list headings the parser doesn't recognise. Items 3, 4, 6, 7, 9 and 10 were picked up from later notice versions or sentences, so no outcome was lost for those.

### Live labels (labeller v3) and scorecard

| UK date | Route 003 | Route 301 |
|---|---|---|
| 24 Nov | 5 diverted, 4 cancelled weather, 1 operated | 3 cancelled weather, 3 relief diverted (not scored) |
| 25 Nov | 10 operated | 5 operated |
| 26 Nov | 9 operated, 1 cancelled_unknown (data_fault) | 6 operated |
| 27 Nov | 9 operated, 1 cancelled_unknown (data_fault) | 6 operated |
| 28 Nov | 7 operated, 2 cancelled_other | 5 operated |

Scorecard (24 to 28 Nov, 56 sailings scored): lead day 1 Brier 0.024 against 0.019 for "assume it sails" and 0.038 for climatology. Too few disruptions to judge; 29 and 30 November will add the first real test.

### Backfill (`data/forecast_archive/`)

There is no `data/backfill/`; the archive is `data/forecast_archive/` (2.07 million rows, 5.3 MB).

| Model | From | To | Gaps |
|---|---|---|---|
| GFS | 19 Jan 2024 | 28 Nov 2026 (topped up daily) | None; first four days partial |
| ECMWF 0.25 degree | 4 Feb 2024 | 28 Nov 2026 (topped up daily) | None; no gusts at all |
| ECMWF 9 km | 2 Jan 2025 | 23 Nov 2026 | **8 Jan to 30 Sep 2025 missing**; no gusts |
| UK Met Office global 10 km | 6 Aug 2024 | 23 Nov 2026 | Gusts null on 48% of 2024 rows, 21% in 2025, 10% in 2026 |
| UK Met Office 2 km | 6 Aug 2024 | 23 Nov 2026 | Lead day 1 only |

Repo size: the `data` tree is 7.7 MB, 5.3 MB of it the archive; live data grows by about 0.3 MB a day.

## Outcomes vs forecast

Mean wind / max gust in knots at the mid-crossing point over the crossing, from the latest run fetched 24 hours or more before departure (actual leads 24 to 42 hours). 23 and 24 Nov use the GFS archive at lead day 1 (live sea-cell forecasts started too late). Chance is the model's own, from the last prediction made 24 hours or more ahead.

| Day | Sailing | Outcome | ECMWF 9 km | GFS | Chance |
|---|---|---|---|---|---|
| Mon 23 | 301 18:10 Troon | cancelled, weather | | 12/18 (archive) | |
| Mon 23 | 003 19:20 Brodick | diverted to Troon, operational | | 13/18 (archive) | |
| Tue 24 | 003 07:00 Ardrossan | diverted | | 17/18 (archive) | |
| Tue 24 | 301 07:30 Brodick | cancelled, weather | | 17/21 (archive) | |
| Tue 24 | 003 08:20 Brodick | diverted | | 19/25 (archive) | |
| Tue 24 | 003 09:45 Ardrossan | cancelled, weather | | 20/29 (archive) | |
| Tue 24 | 301 10:15 Troon | cancelled, weather | | 21/31 (archive) | |
| Tue 24 | 003 11:05 Brodick | cancelled, weather | | 22/31 (archive) | |
| Tue 24 | 301 12:05 Brodick | cancelled, weather | | 23/31 (archive) | |
| Tue 24 | 003 12:30 Ardrossan | diverted | | 23/31 (archive) | |
| Tue 24 | 003 13:55 Brodick | diverted | | 22/30 (archive) | |
| Tue 24 | 003 15:20 Ardrossan | cancelled, weather | | 21/27 (archive) | |
| Tue 24 | 003 16:40 Brodick | cancelled, weather | | 21/27 (archive) | |
| Tue 24 | 003 18:00 Ardrossan | diverted | | 20/25 (archive) | |
| Thu 26 | 003 19:20 Brodick | cancelled, overnight berthing | 23/32 | 22/29 | 74% |
| Fri 27 | 003 07:00 Ardrossan | cancelled, overnight berthing | 17/32 | 7/13 | 87% |
| Sat 28 | 003 13:55 Brodick | cancelled, operational | 14/24 | 16/20 | 84% |
| Sat 28 | 003 15:20 Ardrossan | cancelled, operational | 13/19 | 16/24 | 88% |
| Sun 29 | 301 10:00 Troon | cancelled, weather | 17/31 | 19/28 | 88% |
| Sun 29 | 301 11:50 Brodick | cancelled, weather | 16/27 | 17/25 | 93% |
| Sun 29 | 301 13:40 Troon | cancelled, weather | 15/21 | 17/28 | 92% |
| Sun 29 | 301 15:30 Brodick | cancelled, weather | 17/24 | 20/29 | 91% |
| Sun 29 | 003 19:20 Brodick | cancelled, overnight berthing | 19/26 | 19/26 | 78% |
| Mon 30 | 003 07:00 Ardrossan | cancelled, overnight berthing | 26/37 | 31/43 | 17% |
| Mon 30 | 301 07:30 Brodick | cancelled, weather (parser missed) | 28/39 | 30/43 | 17% |
| Mon 30 | 003 08:20 Brodick | cancelled, weather | 27/37 | 28/42 | 18% |
| Mon 30 | 003 09:45 Ardrossan | cancelled, weather | 27/37 | 26/40 | 20% |
| Mon 30 | 301 10:15 Troon | cancelled, weather (parser missed) | 27/38 | 25/39 | 34% |
| Mon 30 | 301 12:05 Brodick | cancelled, weather (parser missed) | 25/38 | 25/37 | 49% |
| Mon 30 | 301 14:10 Troon | cancelled, weather (parser missed) | 23/35 | 25/37 | 50% |

What it shows:

- **Big days are caught.** Day-ahead gusts of 35 to 43 kn on 30 November gave 17% to 50% for the seven sailings CalMac cancelled.
- **Overnight berthing is a pattern of its own.** Four cancellations (26 Nov 19:20, 27 Nov 07:00, 29 Nov 19:20, 30 Nov 07:00) were the last sailing from Brodick and the first from Ardrossan, cancelled so Caledonian Isles could berth overnight in Brodick. Three came with day-ahead gusts of only 26 to 32 kn, and the model gave 74% to 87%. This is the spec's pre-emptive cancellation and knock-on (layer 2), which isn't built yet.
- **29 November on route 301 is a miss.** Four Alfred sailings were cancelled with day-ahead mid-Troon gusts of 21 to 31 kn, rated 88% to 93%. Worth checking the wind direction and later runs when the day is labelled (1 December). The mid-Troon cell problem above may play a part.
- **Operational cancellations (28 Nov)** were notified three days ahead, and the model can't foresee them: 84% to 88% is just the technical-risk rate.

## Page

- **Current:** `sailings.json` built at 10:08:22Z, checked about 10:30Z. The 10:27 deploy failed (artifact race), so the page missed one update.
- **Sanity:** ok. Beta banner, noindex and nofollow, "Unofficial" line present; Open-Meteo attribution is rendered by script.
- **Fault: Troon cancellations shown as "missing".** 30 November 10:15, 12:05 and 14:10 show "Missing from CalMac's feed (not confirmed)" at 22%, 22% and 37%. The route summary on the same page quotes CalMac's notice cancelling them. The livestock light is right (red, CalMac).
- **Fault: stale AIS error.** The health block still carries the AIS error from 23 November.

## Recommended changes

1. **Parser: read comma-separated times in list lines, and flag any Depart line it can't read.** *Reason:* silent misses are the worst failure, because nothing tells anyone. *Evidence:* four 30 Nov route 301 cancellations, across four notice versions since 29 Nov 16:52, produced no events and no flags; the page shows them as unconfirmed; the 07:30 will be labelled operated. *Timing:* before the 2 Dec 00:07Z labelling and the 11:17 UK retrain. Otherwise add 30 Nov route 301 to `config/quarantine.yaml`.
2. **Close issue #1 (M).** *Reason:* the alert script won't open a new collect issue while one is open. *Evidence:* opened 27 Nov 00:47 for the CalMac feed outage; every collect since 07:47 that day has passed.
3. **Make page deploys reliable.** Split `publish` into build and deploy jobs (deploy `needs: build`), or retry the deploy step after a short wait. *Evidence:* 145 of 435 runs failed with "No artifacts named github-pages", about one second after a successful upload; gaps of up to 4 hours.
4. **Add four forecast timer fires at 02:23, 08:23, 14:23 and 20:23 UTC** (cron-job.org; keep the :53 ones for GFS and the 06Z and 18Z ECMWF runs). *Reason:* catch ECMWF 00Z and 12Z, and get ECMWF 0.25 into predictions about 4.5 hours sooner. *Evidence:* ECMWF 0.25 not ready at 6.9 hours but ready by 7.7 hours; ECMWF 9 km 00Z caught at 8.0 hours. A repeat fetch writes nothing when the run is unchanged.
5. **Forecast: skip a model when its `meta.json` call fails, rather than writing rows with no run time.** *Evidence:* three ECMWF 9 km fetches wrote 690 to 710 rows each with a null `run_time`.
6. **Parser coverage: fix the other patterns and add the spec's coverage check.** Cover "approx." review times, retimes, "resume with", "berthing is not guaranteed" and unrecognised list headings. Report coverage in `parse` health and warn in sanity below 90%. *Evidence:* 70% coverage this week; 13 unresolved sentences above.
7. **Sanity: warn when a route-day has unconfirmed removals while an active SAILING notice covers that day.** *Reason:* "the parser didn't understand CalMac" should reach the page and Home Assistant within 20 minutes. *Evidence:* today's miss passed the gate as "ok".
8. **Labeller: widen the reason map and narrow the quarantine.** Map "weather / operational" to weather (overnight berthing is a wind decision); map "technical", crew and other non-weather reasons to `cancelled_other`. Let notice-confirmed outcomes inside a quarantine window count. *Evidence:* 26 Nov 19:20 and 27 Nov 07:00 were CalMac-confirmed overnight-berthing cancellations, excluded as `data_fault` and mapped to `cancelled_unknown`.
9. **Housekeeping.** Mark `ais` as paused in health so the page stops showing its error. Cancel the five publish runs queued since 24 November if GitHub allows.

## Draft Phase 2 plan outline

Spec section 11, Phase 2: notice parser, events, vessel state, crossing checks, chaining and simulator, rule baseline, predict, publish and HA YAML. Built already: parser (v2), events, predict, publish, HA YAML, and a stacked model in place of the rule baseline (from Phase 3). Not built: vessel state, crossing checks, chaining and simulator. Ordered by what this week showed:

1. **Parser v3** (recommendations 1 and 6): real 29 and 30 November notices as fixtures; comma lists, retimes, review wording, list headings; re-parse everything; coverage metric and alert. Done when coverage is at least 90% for two weeks and a weekly audit finds no silent misses.
2. **Label and gate fixes** (recommendations 7 and 8): missed-notice sanity check, reason map, quarantine scope; relabel 24 to 30 November.
3. **Operations** (recommendations 2 to 5): reliable deploys, forecast timing, run-time handling. Done when publish succeeds at least 98% of the time and every ECMWF run is logged within 9 hours.
4. **Vessel state log** (`data/vessels/`): operating vessel per route per day from route status, notice text ("MV Caledonian Isles berthing overnight in Brodick") and the config override. Needed before the February fleet change.
5. **Chaining and overnight berthing (layer 2)**: chain each route's sailings into rotations; add an overnight-berthing factor for the last Brodick and first Ardrossan pair, driven by forecast overnight wind and direction at Ardrossan. Calibrate on FOI 4405 last and first sailings. Start deterministic, then add the Monte Carlo knock-on if it pays. *Evidence:* 4 of the 22 weather cancellations in the table above.
6. **CalMac at-risk flags as a model input**: 54 sailings flagged this week; keep logging, then test whether the flag adds skill beyond the forecast once 2 to 3 weeks are labelled.
7. **Diversion layer (layer 4)**: chance an Ardrossan sailing runs via Troon, from FOI 4405 diversion flags and live diversion-day labels; show it on the page.
8. **Claude label review, brought forward from Phase 4**: a daily pass over `data/unparsed/` and diversion days writing `label_reviews.json`, because about 30% of sentences still need a human-level read.
9. **Crossing checks**: stay parked until an AIS source with Clyde coverage exists.

Next step: M closes issue #1 and approves item 1, ideally today, so 30 November labels correctly before the 2 December retrain.
