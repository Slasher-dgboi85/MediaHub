"""MediaHub entry point.

Current development stage: Version 1.0-G (system tray and background tasks).
The foundation from Version 1.0-A (paths, configuration, logging, error
handling) prepares the user folders and log file, the SQLite database from
Version 1.0-B is created or upgraded, and the theme engine from Version 1.0-C
loads the built-in themes, the saved custom themes and the saved theme
selection.  Version 1.0-E adds the PySide6 desktop shell with seven primary
navigation tabs, the page structures and the Settings window.  Version 1.0-F
adds the graphical Theme Customizer (colour wheel, palette generator,
semantic colour editor, live preview and contrast information).  Version
1.0-G adds the system tray icon, the tray context menu, close and minimize
behaviour, notifications and the background task service foundation.

Command line options
--------------------
``--check``
    Start the foundation, the database and the theme engine, print a short
    status and exit.  No PySide6 import and no display are needed.
``--version``
    Print the version and exit.
"""

from __future__ import annotations

import logging
import sys

from app import APP_NAME, __version__
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError, DatabaseError, ThemeError, install_excepthook
from app.core.logging_setup import configure_logging
from app.core.paths import AppPaths
from app.database import Database
from app.themes import ThemeManager

EXIT_OK = 0
EXIT_STARTUP_ERROR = 1


def build_runtime() -> tuple[AppPaths, ConfigManager, Database, ThemeManager]:
    """Prepare folders, configuration, logging, the database and the theme engine.

    Returns the effective user paths, the loaded configuration manager, the
    ready database and the theme manager with the active theme selected.
    Raises :class:`ConfigurationError`, :class:`DatabaseError` or
    :class:`ThemeError` when MediaHub cannot start.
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
        themes = ThemeManager(manager)
        themes.load_themes()
    except (DatabaseError, ThemeError):
        database.close()
        raise
    return paths, manager, database, themes


def run_desktop(
    paths: AppPaths,
    manager: ConfigManager,
    database: Database,
    themes: ThemeManager,
) -> int:
    """Create the Qt application and main window, show it and run the event loop.

    Returns the Qt exit code.  When PySide6 is not installed, a readable
    message is printed to standard error and ``EXIT_STARTUP_ERROR`` is
    returned.  The caller closes the database after this function returns.
    """
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        print(
            f"{APP_NAME} needs PySide6 for the desktop interface. "
            "Install the requirements with: pip install -r requirements.txt "
            f"({exc})",
            file=sys.stderr,
        )
        return EXIT_STARTUP_ERROR

    from app.ui.main_window import MainWindow
    from app.ui.theme_application import ThemeApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_NAME)

    theme_application = ThemeApplication(themes, app)
    theme_application.apply()

    window = MainWindow(
        themes,
        manager,
        theme_application=theme_application,
        paths=paths,
        database=database,
    )
    # Version 1.0-G: the window starts in the tray only when that is saved in
    # the settings and the system tray is available; otherwise it is shown.
    window.show_on_startup()
    exit_code = int(app.exec())
    # Idempotent cleanup in case the event loop ended without a window close.
    window.task_service.shutdown()
    if window.tray is not None:
        window.tray.dispose()
    return exit_code


def main(argv: list[str] | None = None) -> int:
    """Start MediaHub and return the process exit code."""
    args = list(sys.argv[1:] if argv is None else argv)

    if "--version" in args:
        print(f"{APP_NAME} {__version__}")
        return EXIT_OK

    try:
        paths, manager, database, themes = build_runtime()
    except (ConfigurationError, DatabaseError, ThemeError) as exc:
        print(f"{APP_NAME} could not start: {exc}", file=sys.stderr)
        return EXIT_STARTUP_ERROR

    config = manager.config
    logger = logging.getLogger("mediahub.main")
    install_excepthook(logger)

    try:
        active_theme = themes.get_active_theme()
        logger.info(
            "%s %s started (development stage 1.0-G: system tray and background tasks)",
            config.application.name,
            config.application.version,
        )
        logger.info("Settings file: %s", manager.settings_file)
        logger.info("Data folder: %s", paths.data_dir)
        logger.info("Log file: %s", paths.log_file)
        logger.info("Database file: %s (schema version %d)", database.database_file, database.schema_version)
        logger.info("Active theme: %s (%s)", active_theme.name, active_theme.id)
        for warning in manager.warnings:
            logger.warning("%s", warning)
        for warning in themes.contrast_warnings:
            logger.warning("%s", warning)

        if "--check" in args:
            print(f"{APP_NAME} {__version__} - Version 1.0-G system tray foundation is ready.")
            print(f"Settings file: {manager.settings_file}")
            print(f"Database file: {database.database_file} (schema version {database.schema_version})")
            print(f"Active theme: {active_theme.name} ({active_theme.id})")
            logger.info("Startup check finished successfully.")
            return EXIT_OK

        exit_code = run_desktop(paths, manager, database, themes)
        if exit_code == EXIT_OK:
            logger.info("MediaHub closed normally.")
        else:
            logger.warning("MediaHub closed with exit code %d.", exit_code)
        return exit_code
    finally:
        database.close()


if __name__ == "__main__":
    sys.exit(main())
