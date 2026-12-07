"""SealLog: trailer and container seal integrity desk."""

from .check import check
from .model import BookedSeal, Desk, Event, Load, Ticket

__all__ = ["BookedSeal", "Desk", "Event", "Load", "Ticket", "check"]
__version__ = "0.1.0"
