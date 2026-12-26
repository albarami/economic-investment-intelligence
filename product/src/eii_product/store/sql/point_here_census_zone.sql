-- name: point_here_census_zone
-- params: zone_code list[text]
-- returns: zone_code text, period text, indicator text, value numeric, unit text, source_id text
-- order: zone_code, period, indicator
SELECT p.zone_code, p.period, p.indicator, p.value, p.unit, p.source_id
FROM pub_census_zone AS p
WHERE p.zone_code = ANY(:zone_code)
ORDER BY p.zone_code ASC NULLS LAST, p.period ASC NULLS LAST, p.indicator ASC NULLS LAST
