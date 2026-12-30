"""Advanced settings page: version and diagnostic information."""

from __future__ import annotations

import platform

import PySide6
from PySide6.QtCore import qVersion
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QWidget

from app import __version__
from app.ui.settings.pages.base import SettingsPage

DEVELOPMENT_STAGE = "Version 1.0-E (desktop shell, pages and settings)"
"""Development stage reported in diagnostics."""


class AdvancedPage(SettingsPage):
    """Read-only version and diagnostic information.  No secrets are shown."""

    section_id = "advanced"
    title = "Advanced"

    def build_content(self) -> None:
        diagnostics = self.diagnostics()
        self.values: dict[str, str] = dict(diagnostics)
        self.value_fields: dict[str, QLineEdit] = {}
        for name, value in diagnostics.items():
            row = QHBoxLayout()
            row.setSpacing(10)
            label = QLabel(name, self)
            label.setObjectName("filterLabel")
            label.setMinimumWidth(190)
            field = QLineEdit(value, self)
            field.setObjectName("diagnosticField")
            field.setAccessibleName(name)
            field.setReadOnly(True)
            field.setToolTip(value)
            self.value_fields[name] = field
            row.addWidget(label)
            row.addWidget(field, 1)
            self.page_layout.addLayout(row)

        note = QLabel(
            "Diagnostic information only. No account data, tokens or credentials are shown.",
            self,
        )
        note.setObjectName("emptyState")
        note.setWordWrap(True)
        self.page_layout.addWidget(note)

    def diagnostics(self) -> dict[str, str]:
        """Return the diagnostic values shown on this page."""
        config = self.current_config
        app = QApplication.instance()
        database = self.database
        try:
            schema_version = str(database.schema_version)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - diagnostics must never fail
            schema_version = "not available"
        return {
            "Application version": config.application.version,
            "Package version": __version__,
            "Development stage": DEVELOPMENT_STAGE,
            "Python version": platform.python_version(),
            "PySide6 version": PySide6.__version__,
            "Qt version": qVersion(),
            "Qt platform": app.platformName() if app is not None else "no Qt application",
            "Database schema version": schema_version,
            "Settings file": str(self.config_manager.settings_file),
            "Database file": str(self.config_manager.database_file),
        }
