-- name: point_here_census_district
-- params: district_key list[text]
-- returns: district_key text, period text, indicator text, value numeric, unit text, source_id text
-- order: district_key, period, indicator
SELECT p.district_key, p.period, p.indicator, p.value, p.unit, p.source_id
FROM pub_census_district AS p
WHERE p.district_key = ANY(:district_key)
ORDER BY p.district_key ASC NULLS LAST, p.period ASC NULLS LAST, p.indicator ASC NULLS LAST
