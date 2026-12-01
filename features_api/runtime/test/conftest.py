"""Test configuration."""

import os

# src.app builds its database settings on import; no connection is made.
os.environ.setdefault("POSTGRES_HOST", "localhost")
