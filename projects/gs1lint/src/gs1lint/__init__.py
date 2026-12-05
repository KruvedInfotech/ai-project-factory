"""Gs1Lint: receiving-dock GS1-128 / element-string lint."""

from .lint import lint
from .model import Desk, Expected, Scan, Ticket

__all__ = ["Desk", "Expected", "Scan", "Ticket", "lint"]
__version__ = "0.1.0"
