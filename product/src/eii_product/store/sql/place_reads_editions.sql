-- name: place_reads_editions
-- params:
-- returns: source_release text, category_ids text
-- order: source_release, category_ids
SELECT p.source_release, p.category_ids
FROM pub_place_fsq AS p
GROUP BY p.source_release, p.category_ids
ORDER BY p.source_release ASC NULLS LAST, p.category_ids ASC NULLS LAST
