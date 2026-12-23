-- name: construction_pipeline_municipalities
-- params:
-- returns: municipality_code text, name_en text, name_ar text, geometry geometry, source_id text
-- order: municipality_code
SELECT m.municipality_code, m.name_en, m.name_ar, m.geometry, m.source_id
FROM municipality AS m
ORDER BY m.municipality_code ASC NULLS LAST
