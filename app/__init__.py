"""MediaHub application package.

MediaHub is a local-first Windows desktop application for anime, movies,
TV series, manga, manhwa and novels.  This package contains all application
code.  The top-level ``main.py`` script starts the application.
"""

from __future__ import annotations

APP_NAME = "MediaHub"
"""Product name shown to the user."""

__version__ = "1.0.0a1"
"""Application version.  The development stage is tracked in the README."""

__all__ = ["APP_NAME", "__version__"]
