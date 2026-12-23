-- name: layer_property_resi
-- params: 
-- returns: district_key text, municipality_code text, period text, unit_type text, deal_count bigint, median_price numeric, price_basis text, source_key text
-- order: district_key, period, unit_type
SELECT p.district_key, p.municipality_code, p.period, p.unit_type, p.deal_count, p.median_price, p.price_basis, p.source_key
FROM pub_property_resi AS p
ORDER BY p.district_key ASC NULLS LAST, p.period ASC NULLS LAST, p.unit_type ASC NULLS LAST
