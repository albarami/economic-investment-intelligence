-- name: market_reads_licence_cancelled_span
-- params:
-- returns: municipality_code text, activity_code text, period text
-- order: municipality_code, activity_code, period
SELECT p.municipality_code, p.activity_code, p.period
FROM pub_licence_cancelled AS p
ORDER BY p.municipality_code ASC NULLS LAST, p.activity_code ASC NULLS LAST, p.period ASC NULLS LAST
