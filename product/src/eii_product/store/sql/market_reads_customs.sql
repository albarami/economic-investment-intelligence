-- name: market_reads_customs
-- params: first text, beyond text
-- returns: tariff_code text, origin_iso3 text, period text, value_qar numeric, source_id text
-- order: period, origin_iso3, tariff_code
SELECT p.tariff_code, p.origin_iso3, p.period, p.value_qar, p.source_id
FROM pub_customs_import AS p
WHERE p.tariff_code >= :first AND p.tariff_code < :beyond
ORDER BY p.period ASC NULLS LAST, p.origin_iso3 ASC NULLS LAST, p.tariff_code ASC NULLS LAST
