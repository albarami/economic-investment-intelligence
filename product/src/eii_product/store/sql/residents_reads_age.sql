-- name: residents_reads_age
-- params:
-- returns: municipality_code text, period text, age_group text, indicator text, value numeric, unit text, source_id text
-- order: municipality_code, period, age_group, indicator
SELECT p.municipality_code, p.period, p.age_group, p.indicator, p.value, p.unit, p.source_id
FROM pub_population_age AS p
WHERE p.indicator = 'residents'
ORDER BY p.municipality_code ASC NULLS LAST, p.period ASC NULLS LAST, p.age_group ASC NULLS LAST, p.indicator ASC NULLS LAST
