-- name: place_reads_editions
-- params:
-- returns: source_release text, display_context text
-- order: source_release, display_context
SELECT p.source_release, p.display_context
FROM pub_place AS p
GROUP BY p.source_release, p.display_context
ORDER BY p.source_release ASC NULLS LAST, p.display_context ASC NULLS LAST
