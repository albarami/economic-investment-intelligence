-- name: visit_reads_venues
-- params:
-- returns: venue_key text, venue_kind text, name_en text, name_ar text, region text, period text, indicator text, value bigint, unit text, source_id text
-- order: venue_key, period, indicator
SELECT p.venue_key, p.venue_kind, p.name_en, p.name_ar, p.region, p.period, p.indicator, p.value, p.unit, p.source_id
FROM pub_venue_visits AS p
ORDER BY p.venue_key ASC NULLS LAST, p.period ASC NULLS LAST, p.indicator ASC NULLS LAST
