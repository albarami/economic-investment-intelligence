"""Invented roads and parameters for the build-only traffic diagnostic."""

from fractions import Fraction

from custodian.tests.mobility_fixtures import FLOW_A, FLOW_B

from eii_custodian.assignment_spike.inputs import Link, Node, Roads
from eii_custodian.assignment_spike.params import Parameters


def roads():
    return Roads(
        (
            Node("SYN-A", Fraction(0), Fraction(0)),
            Node("SYN-B", Fraction(0), Fraction(1)),
        ),
        (
            Link("SYN-AB", "SYN-A", "SYN-B", Fraction(1000), "primary"),
            Link("SYN-BA", "SYN-B", "SYN-A", Fraction(1000), "primary"),
        ),
        {
            str(FLOW_A): (Fraction(0), Fraction(0)),
            str(FLOW_B): (Fraction(0), Fraction(1)),
        },
    )


def parameters():
    return Parameters(
        Fraction(1),
        2,
        {"primary": Fraction(60)},
        {"primary": Fraction(1000)},
        (),
        1,
        Fraction(10),
    )
