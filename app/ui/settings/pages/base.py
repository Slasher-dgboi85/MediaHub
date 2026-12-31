"""Shared base classes for the Settings pages.

Settings pages use the existing :class:`~app.core.config.ConfigManager` for
every changed value.  They never keep a second settings system: a change
replaces only the affected field of the current configuration and saves it
through ``ConfigManager.save()``.  Unknown options in the user file stay
ignored as before, and other settings are not touched.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from app.core.config import AppConfig, ConfigManager
from app.core.errors import ConfigurationError
from app.core.paths import AppPaths
from app.themes import ThemeManager
from app.ui.theme_application import ThemeApplication


def repolish(widget: QWidget) -> None:
    """Re-apply the style sheet to ``widget`` after a dynamic property change."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class SettingsPage(QWidget):
    """Base class of one Settings section page."""

    section_id: str = ""
    title: str = ""

    settings_saved = Signal()
    """Emitted after a setting was saved successfully."""

    def __init__(
        self,
        *,
        config_manager: ConfigManager,
        themes: ThemeManager,
        theme_application: ThemeApplication,
        paths: AppPaths | None = None,
        database: object | None = None,
        tray_available: bool | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsPage")
        self.config_manager = config_manager
        self.themes = themes
        self.theme_application = theme_application
        self.paths = paths if paths is not None else config_manager.paths
        self.database = database
        if tray_available is None:
            from PySide6.QtWidgets import QSystemTrayIcon

            try:
                tray_available = bool(QSystemTrayIcon.isSystemTrayAvailable())
            except Exception:  # noqa: BLE001 - tray check must never fail
                tray_available = False
        self.tray_available = bool(tray_available)
        self._loading = False

        self.page_layout = QVBoxLayout(self)
        self.page_layout.setContentsMargins(0, 0, 0, 0)
        self.page_layout.setSpacing(12)

        self.title_label = QLabel(self.title, self)
        self.title_label.setObjectName("pageTitle")
        self.title_label.setWordWrap(True)
        self.page_layout.addWidget(self.title_label)

        self.build_content()

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("settingsMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setProperty("error", "false")
        self.message_label.setProperty("success", "false")
        self.page_layout.addWidget(self.message_label)
        self.page_layout.addStretch(1)

    # -- Hooks ------------------------------------------------------------

    def build_content(self) -> None:
        """Create the page widgets.  Subclasses override this."""

    def refresh(self) -> None:
        """Read the current values again, for example when the page is shown."""

    # -- Helpers ----------------------------------------------------------

    @property
    def current_config(self) -> AppConfig:
        """The configuration that is loaded now."""
        return self.config_manager.config

    def show_message(self, text: str, *, error: bool = False, success: bool = False) -> None:
        """Show a save or error message below the page content."""
        self.message_label.setText(text)
        self.message_label.setProperty("error", "true" if error else "false")
        self.message_label.setProperty("success", "true" if success and not error else "false")
        repolish(self.message_label)

    def save_config(self, updated: AppConfig) -> bool:
        """Save ``updated`` with :class:`ConfigManager`.

        Returns ``True`` on success.  A failure shows a readable message and
        keeps the old configuration.
        """
        try:
            self.config_manager.save(updated)
        except ConfigurationError as exc:
            self.show_message(f"Could not save settings: {exc}", error=True)
            return False
        self.show_message("Settings saved.", success=True)
        self.settings_saved.emit()
        return True


class PlaceholderSettingsPage(SettingsPage):
    """A settings section that explains a feature planned for a later stage.

    Planned options are shown as disabled check boxes.  They do not look
    functional and cannot be changed until the feature exists.
    """

    description: str = ""
    planned_options: tuple[str, ...] = ()

    def build_content(self) -> None:
        self.notice_label = QLabel(self.description, self)
        self.notice_label.setObjectName("noticeBanner")
        self.notice_label.setWordWrap(True)
        self.page_layout.addWidget(self.notice_label)

        self.status_label = QLabel(
            "Status: planned for a later version. These options are not active yet.",
            self,
        )
        self.status_label.setObjectName("emptyState")
        self.status_label.setWordWrap(True)
        self.page_layout.addWidget(self.status_label)

        self.options: dict[str, QCheckBox] = {}
        for option in self.planned_options:
            check = QCheckBox(option, self)
            check.setObjectName("plannedOption")
            check.setEnabled(False)
            check.setChecked(False)
            check.setToolTip("Planned for a later version.")
            self.options[option] = check
            self.page_layout.addWidget(check)
