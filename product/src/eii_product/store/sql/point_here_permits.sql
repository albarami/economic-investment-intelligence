-- name: point_here_permits
-- params: municipality_code list[text]
-- returns: municipality_code text, period text, document_type text, permit_type text, building_type text, document_count bigint, source_id text
-- order: municipality_code, period, document_type, permit_type, building_type
SELECT p.municipality_code, p.period, p.document_type, p.permit_type, p.building_type, p.document_count, p.source_id
FROM pub_building_permits AS p
WHERE p.municipality_code = ANY(:municipality_code)
ORDER BY p.municipality_code ASC NULLS LAST, p.period ASC NULLS LAST, p.document_type ASC NULLS LAST, p.permit_type ASC NULLS LAST, p.building_type ASC NULLS LAST
