"""Local SCR-2 reference implementation."""
from .core import Document
from .engine import full_audit
from .journal import Journal

__version__ = "0.4.0"
__all__ = ["Document", "Journal", "full_audit"]