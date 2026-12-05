import secrets
from typing import Protocol


class DigitSelector(Protocol):
    """Strategy interface for selecting the next digit to collect."""

    def next_digit(self) -> int:
        """Return an integer digit in [0, 9]."""


class RandomDigitSelector:
    """Uniform random selector over digits 0-9.

    Isolated behind DigitSelector so balanced/frequency-aware selection can be
    swapped in later without modifying API handlers.
    """

    def next_digit(self) -> int:
        return secrets.randbelow(10)
