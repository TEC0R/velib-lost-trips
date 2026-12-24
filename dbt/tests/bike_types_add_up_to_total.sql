-- Severity (warn) is set in _singular_tests.yml.
-- Mechanical + ebike must equal the all-types count. A third bike type, a renamed struct
-- field or a null split (is distinct from catches NULLs) makes rows come back here.
select
    station_id,
    fetched_at,
    num_bikes_available,
    num_mechanical_available,
    num_ebike_available
from {{ ref('stg_station_status') }}
where num_mechanical_available + num_ebike_available is distinct from num_bikes_available
