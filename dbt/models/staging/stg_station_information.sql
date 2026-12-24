-- Staging of the Velib' station_information snapshots: renames and casts only, no filter,
-- no deduplication, so every daily snapshot of a station is kept. Grain: one row per
-- station per snapshot (station_id, fetched_at).
with source as (

    select
        cast(station_id as bigint) as station_id,
        cast(stationCode as varchar) as stationCode,
        cast(name as varchar) as name,
        cast(lat as double) as lat,
        cast(lon as double) as lon,
        cast(capacity as bigint) as capacity,
        cast(station_opening_hours as json) as station_opening_hours,
        cast(rental_methods as varchar[]) as rental_methods,
        cast(fetched_at as timestamptz) as fetched_at,
        cast(feed_last_updated as timestamptz) as feed_last_updated
    from {{ source('velib', 'station_information') }}

)

select
    station_id,
    fetched_at,
    stationCode as station_code,
    name,
    lat,
    lon,
    capacity,
    station_opening_hours,
    -- list of payment methods, kept as a list: one station can accept several
    rental_methods,
    feed_last_updated
from source
