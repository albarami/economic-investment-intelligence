-- name: layer_fc_company_fields
-- params:
-- returns: registration_number text, name_en text, name_ar text, source_id text
-- order: registration_number
SELECT p.registration_number, p.name_en, p.name_ar, p.source_id
FROM pub_register_company AS p
WHERE p.source_id = 'fc_register/file'
ORDER BY p.registration_number ASC NULLS LAST
