-- name: market_reads_licence_issued
-- params: activity_codes list[text]
-- returns: municipality_code text, activity_code text, period text, issued_count bigint, source_id text
-- order: activity_code, municipality_code, period
SELECT p.municipality_code, p.activity_code, p.period, p.issued_count, p.source_id
FROM pub_licence_issued AS p
WHERE p.activity_code = ANY(:activity_codes)
ORDER BY p.activity_code ASC NULLS LAST, p.municipality_code ASC NULLS LAST, p.period ASC NULLS LAST
