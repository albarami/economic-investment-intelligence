-- name: market_reads_licence_cancelled
-- params: activity_codes list[text]
-- returns: municipality_code text, activity_code text, period text, cancelled_count bigint, bulk_month text, source_id text
-- order: activity_code, municipality_code, period
SELECT p.municipality_code, p.activity_code, p.period, p.cancelled_count, CASE WHEN p.bulk_month THEN 'true' ELSE 'false' END AS bulk_month, p.source_id
FROM pub_licence_cancelled AS p
WHERE p.activity_code = ANY(:activity_codes)
ORDER BY p.activity_code ASC NULLS LAST, p.municipality_code ASC NULLS LAST, p.period ASC NULLS LAST
