"""Compare result sets across platforms by value (design 03, NL check)."""

from decimal import Decimal


def normalize(rows: list[tuple]) -> list[tuple]:
    """Make two result sets comparable whatever their column names and order.

    The SQL each platform generates may name or order columns differently, so
    each row becomes a sorted tuple of its values, and numbers are rounded to
    4 decimal places. The rows are then sorted.
    """

    def cell(value):
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            return str(round(Decimal(str(value)), 4).normalize())
        return str(value)

    return sorted(tuple(sorted(cell(v) for v in row)) for row in rows)
