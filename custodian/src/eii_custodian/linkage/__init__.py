"""Linkage of the four source feeds on keyed tokens.

A registration number is normalised and a placeholder is rejected. Membership
of that number in the register file is the checked feed's duty, not this
package's.
"""

from eii_custodian.linkage.guard import guard
from eii_custodian.linkage.link import link
from eii_custodian.linkage.refusals import LinkageRefusal

__all__ = ["LinkageRefusal", "guard", "link"]
