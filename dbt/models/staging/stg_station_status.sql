-- Staging of the Velib' station_status snapshots: renames and casts only, no filter,
-- no deduplication. Grain: one row per station per snapshot (station_id, fetched_at).
with source as (

    select
        cast(station_id as bigint) as station_id,
        cast(stationCode as varchar) as stationCode,
        cast(is_installed as bigint) as is_installed,
        cast(is_renting as bigint) as is_renting,
        cast(is_returning as bigint) as is_returning,
        cast(num_bikes_available as bigint) as num_bikes_available,
        cast(num_bikes_available_types as struct(mechanical bigint, ebike bigint)[]) as num_bikes_available_types,
        cast(num_docks_available as bigint) as num_docks_available,
        cast(station_opening_hours as json) as station_opening_hours,
        cast(last_reported as bigint) as last_reported,
        cast(fetched_at as timestamptz) as fetched_at,
        cast(feed_last_updated as timestamptz) as feed_last_updated
    from {{ source('velib', 'station_status') }}

)

select
    station_id,
    fetched_at,
    stationCode as station_code,

    -- strict cast: the source holds 0/1; any other value (2, -1, null) becomes null, which
    -- the not_null test on the model reports as a warning, so a 2 cannot silently become false
    case is_installed when 1 then true when 0 then false end as is_installed,
    case is_renting when 1 then true when 0 then false end as is_renting,
    case is_returning when 1 then true when 0 then false end as is_returning,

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
