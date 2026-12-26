-- name: resolve_municipality
-- params:
-- returns: municipality_code text, name_en text, name_ar text, geometry geometry, source_id text
-- order: municipality_code
select m.municipality_code, m.name_en, m.name_ar, m.geometry, m.source_id
from municipality as m
order by m.municipality_code asc nulls last
