-- name: place_reads_places
-- params: category_ids list[text]
-- returns: fsq_place_id text, name text, name_ar text, category_ids text, lon numeric, lat numeric, source_id text
-- order: fsq_place_id
SELECT p.fsq_place_id, p.name, p.name_ar, p.category_ids, p.lon, p.lat, p.source_id
FROM pub_place_fsq AS p
WHERE p.category_ids = ANY(:category_ids) AND p.date_closed IS NULL
ORDER BY p.fsq_place_id ASC NULLS LAST
