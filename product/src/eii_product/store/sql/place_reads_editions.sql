-- name: place_reads_editions
-- params:
-- returns: source_release text
-- order: source_release
SELECT p.source_release
FROM pub_place AS p
GROUP BY p.source_release
ORDER BY p.source_release ASC NULLS LAST
