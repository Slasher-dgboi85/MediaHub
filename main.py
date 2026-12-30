"""MediaHub entry point.

Current development stage: Version 1.0-B (database foundation).  The
foundation from Version 1.0-A (paths, configuration, logging, error handling)
is used to prepare the user folders and log file, and the SQLite database is
created or upgraded.  The PySide6 desktop shell is added in a later stage.

Command line options
--------------------
``--check``
    Start the foundation and the database, log the result and exit.  Used by
    automated checks.
``--version``
    Print the version and exit.
"""

from __future__ import annotations

import logging
import sys

from app import APP_NAME, __version__
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError, DatabaseError, install_excepthook
from app.core.logging_setup import configure_logging
from app.core.paths import AppPaths
from app.database import Database

EXIT_OK = 0
EXIT_STARTUP_ERROR = 1


def build_runtime() -> tuple[AppPaths, ConfigManager, Database]:
    """Prepare folders, configuration, logging and the database.

    Returns the effective user paths, the loaded configuration manager and the
    ready database.  Raises :class:`ConfigurationError` or :class:`DatabaseError`
    when MediaHub cannot start.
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

    database = Database(manager.database_file)
    try:
        database.initialize()
    except DatabaseError:
        database.close()
        raise
    return paths, manager, database


def main(argv: list[str] | None = None) -> int:
    """Start MediaHub and return the process exit code."""
    args = list(sys.argv[1:] if argv is None else argv)

    if "--version" in args:
        print(f"{APP_NAME} {__version__}")
        return EXIT_OK

    try:
        paths, manager, database = build_runtime()
    except (ConfigurationError, DatabaseError) as exc:
        print(f"{APP_NAME} could not start: {exc}", file=sys.stderr)
        return EXIT_STARTUP_ERROR

    config = manager.config
    logger = logging.getLogger("mediahub.main")
    install_excepthook(logger)

    try:
        logger.info("%s %s started (development stage 1.0-B: database foundation)", config.application.name, config.application.version)
        logger.info("Settings file: %s", manager.settings_file)
        logger.info("Data folder: %s", paths.data_dir)
        logger.info("Log file: %s", paths.log_file)
        logger.info("Database file: %s (schema version %d)", database.database_file, database.schema_version)
        for warning in manager.warnings:
            logger.warning("%s", warning)

        print(f"{APP_NAME} {__version__} - Version 1.0-B foundation is ready.")
        print(f"Settings file: {manager.settings_file}")
        print(f"Database file: {database.database_file} (schema version {database.schema_version})")
        print("The desktop interface is added in a later development stage. Nothing to open yet.")

        if "--check" in args:
            logger.info("Startup check finished successfully.")
        return EXIT_OK
    finally:
        database.close()


if __name__ == "__main__":
    sys.exit(main())
