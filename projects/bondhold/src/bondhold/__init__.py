"""BondHold: bonded-warehouse dwell clock."""

from .clock import run_clock
from .model import Ticket

__all__ = ["Ticket", "run_clock"]
__version__ = "0.1.0"
