"""Temporary replacements for reviewed places whose released points are wrong."""

from types import MappingProxyType

# Decision 0248: the reviewed Lusail row is a shape of separate parts, and its
# released point stands in a part far from the city. The entry goes when a
# release that holds the repaired row is live.
WITHDRAWN_PLACES = MappingProxyType({"landmark:0": "district:QAT001069812"})

# Decision 0256: search alone answers this landmark's names with the reviewed
# place. Its original point remains available to areas and map layers.
SEARCH_REPLACEMENTS = MappingProxyType({"lm-8ca0-c7ea-cb8a-759e": "landmark:2"})
