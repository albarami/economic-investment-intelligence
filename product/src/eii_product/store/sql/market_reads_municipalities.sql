-- name: market_reads_municipalities
-- params:
-- returns: municipality_code text, source_id text
-- order: municipality_code
SELECT m.municipality_code, m.source_id
FROM municipality AS m
ORDER BY m.municipality_code ASC NULLS LAST
