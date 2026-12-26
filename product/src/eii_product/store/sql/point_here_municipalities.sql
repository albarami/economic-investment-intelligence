-- name: point_here_municipalities
-- params:
-- returns: municipality_code text, name_en text, name_ar text, geometry geometry, source_id text
-- order: municipality_code
SELECT p.municipality_code, p.name_en, p.name_ar, p.geometry, p.source_id
FROM municipality AS p
ORDER BY p.municipality_code ASC NULLS LAST
