"""Unified MCP server exposing `wa-setpieces` and `wa-goalkeeping` tools."""
from __future__ import annotations

from .server import main, mcp

__version__ = "1.0.0"

__all__ = ["__version__", "main", "mcp"]
