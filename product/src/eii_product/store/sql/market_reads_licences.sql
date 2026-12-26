-- name: market_reads_licences
-- params: activity_codes list[text]
-- returns: municipality_code text, activity_code text, activity_name_ar text, period text, active_count bigint, source_id text
-- order: activity_code, municipality_code, period
SELECT p.municipality_code, p.activity_code, p.activity_name_ar, p.period, p.active_count, p.source_id
FROM pub_licence_active AS p
WHERE p.activity_code = ANY(:activity_codes)
ORDER BY p.activity_code ASC NULLS LAST, p.municipality_code ASC NULLS LAST, p.period ASC NULLS LAST
