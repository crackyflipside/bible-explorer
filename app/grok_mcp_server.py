#!/usr/bin/env python3
"""Compatibility entry point. The read-only stdio MCP server is now app/bible_mcp_server.py."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bible_mcp_server import *  # noqa: F401,F403

if __name__ == "__main__":
    from bible_mcp_server import main
    sys.exit(main())
