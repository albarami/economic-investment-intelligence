-- name: market_reads_hotel_months
-- params: indicator text
-- returns: period text, star_class text, indicator text, value numeric, unit text, source_id text
-- order: star_class, period, indicator
SELECT p.period, p.star_class, p.indicator, p.value, p.unit, p.source_id
FROM pub_hotel_monthly AS p
WHERE p.indicator = :indicator
ORDER BY p.star_class ASC NULLS LAST, p.period ASC NULLS LAST, p.indicator ASC NULLS LAST
