"""Temporary replacements for reviewed places whose released points are wrong."""

from types import MappingProxyType

# Decision 0248: the reviewed Lusail row is a shape of separate parts, and its
# released point stands in a part far from the city. The entry goes when a
# release that holds the repaired row is live.
WITHDRAWN_PLACES = MappingProxyType({"landmark:0": "district:QAT001069812"})
