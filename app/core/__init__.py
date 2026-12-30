"""Core services of MediaHub: paths, configuration, logging and errors.

This package has no dependency on the user interface or on third-party
packages.  Every other package may import from it.
"""

from __future__ import annotations

from app.core.config import AppConfig, ConfigManager
from app.core.errors import (
    BackgroundError,
    ConfigurationError,
    DatabaseError,
    DuplicateRecordError,
    MediaError,
    MediaHubError,
    SourceError,
    TTSError,
    ThemeError,
    install_excepthook,
)
from app.core.logging_setup import configure_logging, get_logger
from app.core.paths import AppPaths

__all__ = [
    "AppConfig",
    "AppPaths",
    "BackgroundError",
    "ConfigManager",
    "ConfigurationError",
    "DatabaseError",
    "DuplicateRecordError",
    "MediaError",
    "MediaHubError",
    "SourceError",
    "TTSError",
    "ThemeError",
    "configure_logging",
    "get_logger",
    "install_excepthook",
]
