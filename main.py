"""MediaHub entry point.

Version 1.0-A contains the application foundation only: path management,
configuration, logging and error handling.  The PySide6 desktop shell is added
in a later stage.  ``python main.py`` loads the configuration, prepares the
user folders and log file, and reports that the foundation is ready.

Command line options
--------------------
``--check``
    Start the foundation, log the result and exit.  Used by automated checks.
``--version``
    Print the version and exit.
"""

from __future__ import annotations

import logging
import sys

from app import APP_NAME, __version__
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError, install_excepthook
from app.core.logging_setup import configure_logging
from app.core.paths import AppPaths

EXIT_OK = 0
EXIT_STARTUP_ERROR = 1

# Used only when configuration and logging could not be started.
_fallback_logger = logging.getLogger("mediahub.main")


def build_runtime() -> tuple[AppPaths, ConfigManager]:
    """Prepare folders, configuration and logging.

    Returns the effective user paths and the loaded configuration manager.
    Raises :class:`ConfigurationError` when MediaHub cannot start.
    """
    base_paths = AppPaths.default()
    try:
        base_paths.ensure_user_directories()
    except OSError as exc:
        raise ConfigurationError("Cannot create the MediaHub user folders.", details=str(exc)) from exc

    manager = ConfigManager(base_paths)
    config = manager.load()
    paths = manager.paths

    configure_logging(
        paths.log_file,
        level=config.logging.level,
        max_bytes=config.logging.max_bytes,
        backup_count=config.logging.backup_count,
    )
    return paths, manager


def main(argv: list[str] | None = None) -> int:
    """Start MediaHub and return the process exit code."""
    args = list(sys.argv[1:] if argv is None else argv)

    if "--version" in args:
        print(f"{APP_NAME} {__version__}")
        return EXIT_OK

    try:
        paths, manager = build_runtime()
    except ConfigurationError as exc:
        print(f"{APP_NAME} could not start: {exc}", file=sys.stderr)
        return EXIT_STARTUP_ERROR

    config = manager.config
    logger = logging.getLogger("mediahub.main")
    install_excepthook(logger)

    logger.info("%s %s started (development stage 1.0-A: foundation)", config.application.name, config.application.version)
    logger.info("Settings file: %s", manager.settings_file)
    logger.info("Data folder: %s", paths.data_dir)
    logger.info("Log file: %s", paths.log_file)
    for warning in manager.warnings:
        logger.warning("%s", warning)

    print(f"{APP_NAME} {__version__} - Version 1.0-A foundation is ready.")
    print(f"Settings file: {manager.settings_file}")
    print("The desktop interface is added in a later development stage. Nothing to open yet.")

    if "--check" in args:
        logger.info("Startup check finished successfully.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
