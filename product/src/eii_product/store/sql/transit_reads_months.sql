-- name: transit_reads_months
-- params:
-- returns: period text, mode text, riders bigint, anomaly_flag text, source_id text
-- order: period, mode
SELECT p.period, p.mode, p.riders, CASE WHEN p.anomaly_flag THEN 'true' ELSE 'false' END AS anomaly_flag, p.source_id
FROM pub_transit_monthly AS p
ORDER BY p.period ASC NULLS LAST, p.mode ASC NULLS LAST
