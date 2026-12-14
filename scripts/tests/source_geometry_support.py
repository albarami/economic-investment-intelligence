"""Invented source geometry shared by the isolated core and product test lanes."""


def zone_ring(positions: int) -> list[list[float]]:
    """Invent a closed CCW outline with distinct positions along one edge."""
    return [[n / (positions - 4), 0] for n in range(positions - 3)] + [
        [1, 1],
        [0, 1],
        [0, 0],
    ]
