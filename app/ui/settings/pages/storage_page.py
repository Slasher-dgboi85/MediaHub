"""Storage settings page: shows the storage locations from AppPaths."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from app.ui.settings.pages.base import SettingsPage

STORAGE_PATH_LABELS: tuple[tuple[str, str], ...] = (
    ("config", "Configuration folder"),
    ("data", "Data folder"),
    ("cache", "Cache folder"),
    ("logs", "Logs folder"),
    ("database", "Database location"),
)
"""The storage locations shown on the Storage page: ``(key, label)``."""


class StoragePage(SettingsPage):
    """Read-only view of the folders and database file that MediaHub uses."""

    section_id = "storage"
    title = "Storage"

    def build_content(self) -> None:
        locations = self.storage_locations()
        self.path_fields: dict[str, QLineEdit] = {}
        for key, label in STORAGE_PATH_LABELS:
            row = QHBoxLayout()
            row.setSpacing(10)
            name = QLabel(label, self)
            name.setObjectName("filterLabel")
            name.setMinimumWidth(170)
            field = QLineEdit(locations[key], self)
            field.setObjectName("pathField")
            field.setAccessibleName(label)
            field.setReadOnly(True)
            field.setToolTip(locations[key])
            self.path_fields[key] = field
            row.addWidget(name)
            row.addWidget(field, 1)
            self.page_layout.addLayout(row)

        note = QLabel(
            "Folders come from AppPaths (and the MEDIAHUB_HOME variable when it is set). "
            "Optional folder overrides can be set in the storage section of settings.json; "
            "the database file name is configured there too.",
            self,
        )
        note.setObjectName("emptyState")
        note.setWordWrap(True)
        self.page_layout.addWidget(note)

    def storage_locations(self) -> dict[str, str]:
        """Return the current storage locations as ``{key: path text}``."""
        return {
            "config": str(self.paths.config_dir),
            "data": str(self.paths.data_dir),
            "cache": str(self.paths.cache_dir),
            "logs": str(self.paths.logs_dir),
            "database": str(self.config_manager.database_file),
        }
