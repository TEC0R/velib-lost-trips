# Episode rules: empty and full station episodes

Draft, 24 December 2026. Applies [the scoping note](scoping-note.md) as fixed: it does not
change a metric. It writes down what the scoping note leaves open for the intermediate
model, so that the model can be built without guessing, and records the owner's decisions
of 24 December 2026 on the three open questions.

Figures marked "measured" come from the snapshots of 24 December 2026 only (45 snapshots,
10:56 to 15:15 Paris time, 68,682 rows, 1,528 stations). One partial day, no peak hour in
it: they size a rule, they are not results. Figures in the examples are illustrative.

## What an episode is

An episode is an unbroken run of snapshots of one station where one condition holds. The
minutes of an episode are the minutes lost trips and detours are estimated on.

```
stg_station_status  (one row per station per snapshot, already staged)
        |
        v
int episodes        (one row per station, kind and run of snapshots)   <- this doc
        |
        v
marts               (cut by Paris day and slot, times the usual rate)  <- later
```

The episode model reads `stg_station_status` only. `station_information` is not needed
(capacity is only used by option 1, variant C).

## Kinds

| `kind` | Condition on a snapshot | Why |
|---|---|---|
| `empty_all` | installed, renting, `num_bikes_available = 0` | scoping note: empty station |
| `empty_mechanical` | installed, renting, `num_mechanical_available = 0` | partly empty: no mechanical bike |
| `empty_electric` | installed, renting, `num_ebike_available = 0` | partly empty: no electric bike |
| `full` | installed, returning, `num_docks_available = 0` | scoping note: full station |

- Kinds overlap: an `empty_all` snapshot is also `empty_mechanical` and `empty_electric`.
  Why: each type has its own usual rate, so each kind is its own row set.
- Never sum minutes or lost trips across kinds. Why: it counts the same minute two or three
  times, and the scoping note forbids adding lost trips and detours.
- `empty_all` is the headline kind; the two partial kinds are reported next to it.
- A null flag (strict cast) means the condition is false, not true. Why: an unknown status
  must not create an episode. None today (0 rows with a null flag, measured).
- A null mechanical or electric count means the condition is false for that kind (unknown
  is not empty), by the same reasoning. None today (0 rows with a null count, measured).

## Grain and key

- Grain: one row per station, per kind, per episode.
- Key: (`station_id`, `kind`, `started_at`), natural composite, tested unique (warn) like
  the staging key.
  Why: `started_at` never changes while an episode stays open, so a later incremental
  merge matches the same row.
- Measured: no duplicate key among the 3,395 episodes of the four kinds (checked in each kind and `end_reason` group).

| Column | Meaning |
|---|---|
| `station_id`, `kind` | key part |
| `started_at` | `fetched_at` of the first snapshot where the condition holds (key part) |
| `last_seen_at` | `fetched_at` of the last snapshot where the condition holds |
| `ended_at` | `fetched_at` of the closing snapshot; null when the episode is censored |
| `counted_until_at` | `coalesce(ended_at, last_seen_at)`: where the counted minutes stop |
| `minutes` | `(counted_until_at - started_at)` in minutes |
| `n_snapshots` | snapshots in the condition |
| `end_reason` | `recovered`, `status_change`, `gap`, `left_feed` or `open` |
| `is_start_observed` | false when the first snapshot has no earlier snapshot to compare |

`started_at` and `ended_at` stay in UTC (`timestamptz`); the Paris day and slot are cut in
the mart.

## Opening rule

- An episode opens at a snapshot where the condition holds and the previous snapshot of
  the same station either does not hold it, does not exist, or is more than 660 s earlier.
  Why: the opening is the first snapshot that shows the condition.
- `is_start_observed` is false when there is no previous snapshot, or the previous one is
  more than 660 s earlier. Why: the real start is unknown, so the episode may be longer
  than its minutes. Measured, `empty_all`: 55 of 455 episodes start at the first snapshot
  of the data.

## Closing rule and minutes

- The interval between two consecutive snapshots takes the state of the earlier one
  (left endpoint). An interval counts in `minutes` when its earlier snapshot holds the
  condition and the gap is at most 660 s.
  Why: one rule for every interval. The start is early on average by half an interval and
  the end by half an interval too, so the errors cancel; the scoping note already states
  ±5 minutes.
- The closing snapshot is the first snapshot of the station where the condition no longer
  holds. `ended_at` is its `fetched_at`, and the interval up to it counts.
  Why: it is the first time the feed shows the station recovered.
- A closing snapshot with the station not installed, or not renting (empty kinds) or not
  returning (`full`), gives `end_reason = status_change`. Why: the station stopped offering
  the service, so nothing is lost any more, whatever the bike count says.
- Otherwise the reason is `recovered`.

Worked example, `empty_all`, one station, illustrative:

| `fetched_at` | bikes | state | episode |
|---|---|---|---|
| 08:00 | 3 | not empty | none |
| 08:05 | 0 | empty | opens, `started_at` 08:05 |
| 08:10 | 0 | empty | |
| 08:15 | 0 | empty | `last_seen_at` 08:15 |
| 08:20 | 2 | not empty | `ended_at` 08:20, `minutes` 15, `recovered` |

| `fetched_at` | bikes | renting | episode |
|---|---|---|---|
| 09:00 | 0 | yes | opens |
| 09:05 | 0 | no | `ended_at` 09:05, `minutes` 5, `status_change` |

Mechanical against electric, illustrative: 2 bikes, 0 mechanical, 2 electric is
`empty_mechanical` only; the station is not in `empty_all`.

## What cuts or censors an episode

| Case | Rule | Why | Measured |
|---|---|---|---|
| Gap above 660 s between two consecutive snapshots of the station | Episode closes as `gap` at `last_seen_at`; the gap interval is not counted; a new episode opens after it with `is_start_observed` false | Nothing says the state held during the gap | normal gaps 273 to 325 s (n 41); then 602, 1,055 and 1,613 s |
| Station absent from the feed | A station that comes back after more than 660 s is a gap (same rule). `left_feed`: the station has no later snapshot while the feed goes on | The station sent nothing | 2 of 1,528 stations last seen before the last snapshot; 0 episodes closed that way; 0 stations skip a snapshot and come back |
| Status change | `status_change` (see closing rule) | Station out of service | 0 episodes closed that way |
| End of the data | `open`: no `ended_at`; minutes stop at `last_seen_at` | The episode may continue | `empty_all`: 54 open at 15:15 |
| Near-duplicate snapshots | Nothing to do: a close pair only adds a short interval, and minutes come from timestamps | The collector guard skips a snapshot under 180 s, so a pair is not expected; staging tests the key | shortest gap 273 s, 0 gaps under 180 s |
| Stale `last_reported_at` | No cut, no filter, no column | It is not a liveness clock (see below) | see below |
| Midnight Paris time | Episode kept whole in intermediate; the mart splits `[started_at, counted_until_at)` by Paris day and slot | A trip lost at 23:55 belongs to one episode; the cut serves the report | no midnight in the data yet: not measured |

**Why 660 s.** The feed runs every 300 s; normal gaps are 273 to 325 s (measured, 41 of 44).
One missed snapshot gives about 600 s (602 s measured once). 660 s is twice the largest
normal gap plus a margin: it bridges one missed snapshot, and cuts at two. An earlier review
proposed 600 s: 602 s falls just above it, so a single missed snapshot would be cut or kept
depending on two seconds of jitter. The lead's "10 minutes = two missed snapshots" is one
missed snapshot, not two. On the current data 660 s and 900 s give the same result, because
no gap lies between 602 and 1,055 s.

Cost of cutting, measured with the 660 s rule against no cut:

| Kind | Episodes cut at 660 s | Episodes if never cut | Minutes counted | Minutes if never cut | Minutes not counted |
|---|---|---|---|---|---|
| `empty_all` | 455 | 371 | 13,508 | 15,953 | 2,445 (15 %) |
| `empty_mechanical` | 1,258 | 778 | 60,499 | 72,478 | 11,979 (17 %) |
| `empty_electric` | 1,164 | 912 | 38,032 | 45,040 | 7,008 (16 %) |
| `full` | 518 | 461 | 11,518 | 13,518 | 2,000 (15 %) |

The two big gaps (1,055 s and 1,613 s) hold about 15 % of the minutes. This is a
conservative choice: lost trips are under-counted, not over-counted. A variant that bridges
a long gap when the condition holds at both ends would win back up to those minutes, but it
assumes the station did not recover and fill again inside the gap; set aside.

**Why `last_reported_at` is not a filter.** `last_reported` is the station's own clock. On
17,849 snapshot pairs where the bike count changed, 14,545 (81.5 %) kept the same
`last_reported_at`: it does not move with activity. Among empty snapshots, 2,510 of 2,791
are under 1 hour old, 281 (10 %) are 1 to 6 hours old and none is older; among full ones 73
of 2,399 (3 %) are 1 to 6 hours old. So a staleness cut would remove rows on a clock that
does not track the station. Not measured: whether a stale 0 is a dead sensor. Five stations
are `empty_all` in every snapshot of the day: they show as long, open episodes and can be
reviewed in the mart (dormant stations are a mart decision, not an episode rule).

Example of a gap, `empty_all`, illustrative:

| `fetched_at` | bikes | episode |
|---|---|---|
| 08:05 | 0 | opens |
| 08:10 | 0 | `last_seen_at` 08:10 |
| 08:35 | 0 | 1,500 s later: first episode closes as `gap` (`minutes` 5, `ended_at` null); second opens, `is_start_observed` false |

## Measured size of the episodes

Rules as above, 660 s, snapshots of 24 December only. `one snapshot` counts episodes seen
in a single snapshot.

| Kind | `recovered` | `open` | `gap` | `status_change` | `left_feed` | Median minutes (`recovered`) |
|---|---|---|---|---|---|---|
| `empty_all` | 291 | 54 | 110 | 0 | 0 | 24.8 |
| `empty_mechanical` | 417 | 302 | 539 | 0 | 0 | 39.7 |
| `empty_electric` | 680 | 169 | 315 | 0 | 0 | 29.8 |
| `full` | 371 | 56 | 91 | 0 | 0 | 15.1 |

All 110 `empty_all` `gap` episodes are one snapshot with 0 minutes: they are the stations
caught by the two big gaps. Median minutes are for closed episodes only, so they are
biased low (long ones are still open or were cut).

## Full refresh first

- The first model is a full refresh: it rebuilds all episodes from `stg_station_status`.
  Why: the rules change at the beginning (the three options below), and a rule change
  needs a rebuild anyway. Today 68,682 rows, about 440,000 a day: the episode query behind
  this doc (four kinds as four windows over the staging view) ran in 0.13 s wall on DuckDB
  (measured; queries kept in the review notes).
- When full refresh stops: the view re-reads every parquet file, about 288 a day, and the
  windows sort every row. Proposal, extrapolated and not measured: re-time the build at 30
  days of data (about 13 million rows, 8,600 files), and move to incremental when one
  episode build passes 5 minutes, or at 100 days, whichever comes first.
- What an incremental version would need later, not designed here: re-read every episode
  with `end_reason = 'open'` and the last snapshot before the new data, then merge on the
  key. The key is stable for an open episode (`started_at` does not move), and a late
  snapshot inside an old gap changes episodes, so the loader needs a rebuild path for a
  backfill.
- Run the full refresh once the options are decided, then compare one day by hand against
  the tables above.

## Alternative: an interval model first

One row per station per pair of consecutive snapshots (flags, seconds, counted or not)
would feed both the minutes and the departures of the usual rate. The mart would cut by
slot directly, with no island logic and no re-split of episodes, and an incremental load
would be append-only. What is lost: episode counts and durations, and `is_start_observed`
(each could be a view on top later).

Set aside for this doc: the request is the episode rules, and episode counts and durations
are what the dashboard of stations that lose the most will show. Nothing here blocks it:
the same rules (660 s, left endpoint, kinds) apply to an interval model, and the owner can
choose to build it under the episodes as the first `int` model. Decided by the owner
(2026-12-24): episodes first; an interval model may come later under them.

## Tests the episode model must carry

All warn, like the rest of the project; each proven by mutation when it is built.

- Key (`station_id`, `kind`, `started_at`): `unique_combination_of_columns` and `not_null`
  on each part.
- `kind` and `end_reason` in their lists (`accepted_values`); `minutes` `not_negative`.
- Singular: no two episodes of the same station and kind overlap
  (`started_at` not before the previous `counted_until_at`).
- Singular: `ended_at` is null if and only if `end_reason` is `gap`, `left_feed` or `open`;
  `minutes` equals `counted_until_at - started_at`.
- Singular: every `empty_all` snapshot lies inside an `empty_mechanical` and an
  `empty_electric` episode (the overlap rule).
- On `stg_station_status` (value tests sit on staging, `.claude/rules/dbt.md`; `sources.yml`
  holds freshness only), a singular test, warn: the gap between consecutive snapshots of
  the feed above 450 s (any missed snapshot; the 600 s proposal of the part 1 review is
  replaced: it sits on the jitter of one missed snapshot). Today 3 gaps above 450 s, all
  above 600 s.

## Open questions of the scoping note

### Option 1: the threshold that separates a rebalancing truck from riders

Decided by the owner (2026-12-24): option A, a change of 5 bikes or more between two
consecutive snapshots is a truck, removed from the usual rate; reviewed on the histogram
after the first week with peaks, never after seeing a lost-trip figure.

Rule to place: a change of `num_bikes_available` between two consecutive snapshots, at or
above the threshold, is a truck, not demand. It is removed from the usual rate (drops from
the departure rate, rises from the arrival rate). Scope of the figures: 63,126 pairs of
consecutive snapshots at most 660 s apart, the whole data (Paris 10:56 to 15:15); departure
pairs need the station installed and renting at both ends, arrival pairs installed and
returning (same 63,126 pairs, same counts of rises on this data). No morning or evening peak is in it, and trucks mostly work in
the morning, so the figures size the rule but cannot calibrate it.

| Option | Rule | Measured, pairs affected | Cost |
|---|---|---|---|
| A | change of 5 bikes or more in one interval | 28 (0.04 %): 10 drops, 18 rises | one number, simple; a real peak surge of 5 could be cut |
| B | change of 3 bikes or more | 374 (0.59 %): 188 drops, 186 rises | cuts ordinary riders (about 13 times more pairs than A) |
| C | change of `max(5, 30 % of bikes + docks)` | 1 | needs capacity per station; no gain on this data; weighs larger stations differently |

Largest change seen: 8 bikes (1 pair); none at 10 or more.

**Decided: A.** A change of 5 bikes or more between two consecutive snapshots is a truck,
removed from the usual rate. It removes 28 pairs, the visible tail (3 to 4 bikes is 346
pairs of normal rider noise), needs no extra data and is easy to explain. Fix it now as the
rule decided before the analysis; look at the histogram once the first week with peaks is
in, and change the number only if the histogram shows a clear gap, never after seeing a
lost-trip figure.

### Option 2: median or mean for the usual rate

Decided by the owner (2026-12-24): option A, mean as a ratio of sums; the median (B) is
published next to it as a sensitivity once 10 comparable working days exist.

Scope: the slot grain of the scoping note (departures per hour). Paris 11:00 to 14:59 of
24 December, the only hours of the data that look like a slot; hours with at least 10
valid intervals; 1,503 stations with at least 3 such hours (4,509 station-hours).
Departures are the drop in bikes when the previous snapshot had bikes, drops of 10 or more
excluded as trucks (none exist; the rule of option 1, variant A, would exclude 10 drops
of 5 or more, counted over the whole data, Paris 10:56 to 15:15, not over 11:00 to 14:59). Only one day exists, so the median is taken across the hours of that day,
not across days: it shows the shape of the median at slot grain, not the real choice.

| Option | Rule | Measured | Cost |
|---|---|---|---|
| A | mean as a ratio of sums: departures over minutes observed, summed over the working days of the same slot | average of per-station means 1.81 departures per hour; mean is 0 at 84 of 1,503 stations | skewed by a few big days; truck rule A removes the biggest jumps |
| B | median across days of the slot's departure total | average of per-station medians 1.68 per hour; median is 0 at 301 of 1,503 stations (20 %), of which 217 have a mean above 0 | undefined with fewer than about 10 comparable days; gives 0 lost trips at stations with sporadic demand |
| C | mean after trimming the top days by a rule | not measurable on one day | one more rule and one more number to fix |

**Decided: A**, mean as a ratio of sums. At the slot grain the median is close to the mean
on average (1.68 against 1.81 per hour), so it is not degenerate; the case for A is
elsewhere. The median is 0 at 301 stations, 217 of which do have departures: for them B
turns every lost trip into 0 although the station loses riders when empty. A ratio of sums
keeps every departure and every minute, and the median over days cannot be computed on one
day. The median (B) is published next to A as a sensitivity once 10 comparable working
days exist. At the 5-minute grain the
median would be 0 at 1,432 of 1,433 stations with a departure (11:00 to 14:59, per
interval): the rate must not be computed per interval.

### Option 3: school holidays

Decided by the owner (2026-12-24): option B, every day kept and tagged with a day type,
each day scored with the usual rate of its own day type.

Facts: 24 December 2026 is a Thursday, inside the Christmas school holidays (calendar to
check against the official Paris zone calendar: about 19 December 2026 to 3 January 2027,
back on 4 January). 25 December and 1 January are public holidays. Measured: 1 day of data,
0 term-time working days, so the usual rate has no term-time reference today.

| Option | Rule | Cost |
|---|---|---|
| A | exclude holiday days from the usual rate | no usual rate at all until term-time days exist (about 4 January 2027 plus 10 working days, around 15 January); nothing to report before |
| B | keep every day, tag each with a day type (public holiday, school holiday, term-time working day) and apply to each day the usual rate of its own day type | holiday rates rest on few days at first; needs a small calendar |
| C | keep every day, one rate | holiday demand is not typical of a working day: the bias is in the headline figure |

**Decided: B.** Nothing is thrown away, and holiday days are not scored against term-time
demand. Every day is kept and tagged with a day type (public holiday, school holiday,
term-time working day), and each day is scored with the usual rate of its own day type. The
term-time headline waits for 10 such days; until then say that the figures are holiday-only.
The calendar (day type per Paris date) is a small seed to add with the usual-rate model,
not now.

## Out of scope here

The dbt models, tests and yml of the episode model, the mart, the usual-rate model, the
dashboard, and the session `TimeZone` setting of the profile (the mart cuts days with a
named zone, as the scoping note says).
