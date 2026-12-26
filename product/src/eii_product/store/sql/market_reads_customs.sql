-- name: market_reads_customs
-- params:
-- returns: tariff_code text, origin_iso3 text, period text, value_qar numeric, source_id text
-- order: period, origin_iso3, tariff_code
SELECT p.tariff_code, p.origin_iso3, p.period, p.value_qar, p.source_id
FROM pub_customs_import AS p
ORDER BY p.period ASC NULLS LAST, p.origin_iso3 ASC NULLS LAST, p.tariff_code ASC NULLS LAST
