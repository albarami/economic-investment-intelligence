-- name: layer_land_prices
-- params: 
-- returns: district_key text, period text, use_category text, guide_price numeric, guide_price_low numeric, guide_price_high numeric, price_basis text, source_id text, geometry geometry, outline_relation text
-- order: district_key, use_category, period
-- guide_price is nullable: published ranges have no single price.
SELECT p.district_key, p.period, p.use_category, p.guide_price, p.guide_price_low, p.guide_price_high, p.price_basis, p.source_id, p.geometry, CASE WHEN p.outline_meets_district THEN 'meets' ELSE 'disjoint' END AS outline_relation
FROM pub_land_price AS p
ORDER BY p.district_key ASC NULLS LAST, p.use_category ASC NULLS LAST, p.period ASC NULLS LAST
