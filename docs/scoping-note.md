# Scoping note: lost trips at empty and full Velib' stations

Draft, 24 December 2026. This is a fictional engagement: a case study built on public
open data, not commissioned by Velib' Metropole and not affiliated with it.

## Client and decision

The client is the Velib' network operator. Every morning, its rebalancing crews decide
which stations to refill with bikes and which to empty before the peak. This project
informs that decision.

## Question

Where and when are trips lost because a station has no bike, and where do riders
detour because a station has no free dock? How many of those would a better morning
rebalancing win back?

## Metrics

Two metrics, reported side by side and never added up: a lost trip and a detour do not
cost the operator the same thing.

### Lost trips (empty station)

A rider who finds no bike often gives up: the trip is lost. The data never shows that
rider. While a station is empty, demand still exists but the feed shows zero departures
(censored demand). Lost trips are therefore estimated, not counted:

> lost trips = usual departure rate × minutes the station is empty

- **Empty:** no bike available (`num_bikes_available = 0`) while the station is installed
  and renting (`is_installed = 1`, `is_renting = 1`). Mechanical and electric bikes are
  tracked separately: a station with mechanical bikes but no electric one is only
  partly empty.
- **Minutes empty:** the time between consecutive snapshots (5 minutes) during which the
  station stays empty.
- **Usual departure rate:** departures per minute at the same station, in the same time
  slot (for example 08:00–09:00), on working days when the station was not empty.
  Departures come from the drop in bikes between two consecutive snapshots.

Illustrative example, not measured: a station that usually sees 0.4 departures a minute
between 08:00 and 09:00 and stays empty for 20 minutes loses about 8 trips.

### Detours (full station)

A rider who finds no free dock has already made the trip but must ride to another
station. Same method, with arrivals:

> detours = usual arrival rate × minutes the station is full

- **Full:** no free dock (`num_docks_available = 0`) while the station is installed and
  accepting returns (`is_returning = 1`).
- **Usual arrival rate:** arrivals per minute, same station, same slot, working days when
  the station was not full.

## Scope

- **Stations:** every installed station in the feed (1,528 on 24 December 2026).
- **Period:** snapshots from 24 December 2026.
- **Days and hours:** working days, morning peak 07:00–10:00 and evening peak
  17:00–20:00, in Paris time. Raw snapshots are stored in UTC and converted.

## Data

| Feed | Frequency | Used for |
|---|---|---|
| `station_status` | every 5 minutes | bikes by type, free docks, station status |
| `station_information` | daily | name, position, capacity |
| Open-Meteo weather | hourly, to add | explaining unusual days |

## Deliverables

1. A dashboard of the stations that lose the most trips and cause the most detours.
2. A daily rebalancing list, exported each morning.
3. A five-page readout with three quantified recommendations.

## Limits

- **Duration known to ±5 minutes:** an empty spell shorter than 5 minutes can be missed.
- **Departures are underestimated:** a 5-minute change is net. Three departures and two
  arrivals show as one departure.
- **Rebalancing trucks:** a truck that adds or removes many bikes at once is not rider
  demand. These jumps are excluded by a rule fixed before the analysis.
- **Upper bound:** some riders walk to a nearby station, so not every lost trip is lost
  to the network.
- **Gaps:** GitHub may delay or skip a scheduled run, which leaves holes in the series.

## Open questions

- The threshold that separates a rebalancing truck from riders.
- Whether the usual rate uses the median rather than the mean, since demand is skewed.
- How to treat school holidays: collection starts during the Christmas holidays, when
  demand is not typical of a working day.
