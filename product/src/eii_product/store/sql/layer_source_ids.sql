-- name: layer_source_ids
-- params:
-- returns: source_id text
-- order: source_id
SELECT p.source_id
FROM source_registry AS p
ORDER BY p.source_id ASC NULLS LAST
