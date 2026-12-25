"""StrapCheck: pallet banding / strapping integrity desk."""

from .desk import run_plan
from .model import Ticket

__all__ = ["Ticket", "run_plan"]
__version__ = "0.1.0"
