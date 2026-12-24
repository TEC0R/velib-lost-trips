-- Severity (warn) is set in _singular_tests.yml.
-- Bikes plus free docks of a station should not exceed its capacity (docks, available or
-- not). A station that does has a capacity below bikes plus free docks, cause not
-- separated, so the capacity is not a safe bound for it. One row per such station, over the
-- last 24 hours of snapshots against the latest station_information snapshot.
with latest_information as (

    select station_id, capacity
    from {{ ref('stg_station_information') }}
    where fetched_at = (select max(fetched_at) from {{ ref('stg_station_information') }})

),

recent_status as (

    select station_id, num_bikes_available, num_docks_available
    from {{ ref('stg_station_status') }}
    where fetched_at >= (select max(fetched_at) from {{ ref('stg_station_status') }}) - interval 24 hour

)

select
    recent_status.station_id,
    latest_information.capacity,
    max(recent_status.num_bikes_available + recent_status.num_docks_available) as max_bikes_plus_docks,
    count(*) as snapshots_over_capacity
from recent_status
inner join latest_information using (station_id)
where recent_status.num_bikes_available + recent_status.num_docks_available > latest_information.capacity
group by recent_status.station_id, latest_information.capacity
