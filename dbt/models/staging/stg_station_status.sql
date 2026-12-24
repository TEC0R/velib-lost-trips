-- Staging of the Velib' station_status snapshots: renames and casts only, no filter,
-- no deduplication. Grain: one row per station per snapshot (station_id, fetched_at).
with source as (

    select
        station_id,
        stationCode,
        is_installed,
        is_renting,
        is_returning,
        num_bikes_available,
        num_bikes_available_types,
        num_docks_available,
        station_opening_hours,
        last_reported,
        fetched_at,
        feed_last_updated
    from {{ source('velib', 'station_status') }}

),

staged as (

    select
        station_id,
        fetched_at,
        stationCode as station_code,

        -- the source holds 0/1; the accepted_values test on the source fails on any other
        -- value, so a 2 cannot silently become false here
        is_installed = 1 as is_installed,
        is_renting = 1 as is_renting,
        is_returning = 1 as is_returning,

        num_bikes_available,
        -- each struct of the list carries one bike type (the other field is null): read
        -- the fields by name, never by list position
        -- list_sum widens to hugeint; cast back to bigint like the other counts
        list_sum(list_transform(num_bikes_available_types, lambda t: t.mechanical))::bigint as num_mechanical_available,
        list_sum(list_transform(num_bikes_available_types, lambda t: t.ebike))::bigint as num_ebike_available,
        num_docks_available,

        station_opening_hours,
        to_timestamp(last_reported) as last_reported_at,
        feed_last_updated
    from source

)

select
    station_id,
    fetched_at,
    station_code,
    is_installed,
    is_renting,
    is_returning,
    num_bikes_available,
    num_mechanical_available,
    num_ebike_available,
    num_docks_available,
    station_opening_hours,
    last_reported_at,
    feed_last_updated
from staged
