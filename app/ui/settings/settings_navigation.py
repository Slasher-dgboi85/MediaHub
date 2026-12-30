"""Category navigation of the Settings window."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

SETTINGS_SECTION_LABELS: tuple[tuple[str, str], ...] = (
    ("general", "General"),
    ("appearance", "Appearance"),
    ("sources", "Sources"),
    ("playback", "Playback"),
    ("reading", "Reading"),
    ("tts", "TTS"),
    ("smart-preload", "Smart Preload"),
    ("background", "Background"),
    ("storage", "Storage"),
    ("library", "Library"),
    ("advanced", "Advanced"),
)
"""The eleven Settings sections in display order: ``(section_id, label)``."""

SETTINGS_SECTION_IDS: tuple[str, ...] = tuple(section_id for section_id, _ in SETTINGS_SECTION_LABELS)
"""Identifiers of the eleven Settings sections in display order."""

SETTINGS_SECTION_TITLES: tuple[str, ...] = tuple(label for _, label in SETTINGS_SECTION_LABELS)
"""Labels of the eleven Settings sections in display order."""


class SettingsNavigation(QWidget):
    """Left category list of the Settings window.

    Signals
    -------
    section_changed(str)
        Emitted with the section identifier when the user selects a category.
    """

    section_changed = Signal(str)

    def __init__(
        self,
        items: tuple[tuple[str, str], ...] = SETTINGS_SECTION_LABELS,
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not items:
            raise ValueError("The settings navigation needs at least one section.")
        self._items = tuple(items)
        self._loading = False
        self.setObjectName("settingsNavigationPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        heading = QLabel("Settings", self)
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)

        self.list = QListWidget(self)
        self.list.setObjectName("settingsNavigation")
        self.list.setAccessibleName("Settings sections")
        self.list.setUniformItemSizes(True)
        for section_id, label in self._items:
            item = QListWidgetItem(label, self.list)
            item.setData(Qt.ItemDataRole.UserRole, section_id)
        layout.addWidget(self.list, 1)
        self.list.currentRowChanged.connect(self._on_row_changed)

    # -- Properties -------------------------------------------------------

    @property
    def section_ids(self) -> tuple[str, ...]:
        """Identifiers of the sections in display order."""
        return tuple(section_id for section_id, _ in self._items)

    @property
    def labels(self) -> tuple[str, ...]:
        """Labels of the sections in display order."""
        return tuple(label for _, label in self._items)

    @property
    def current_section_id(self) -> str | None:
        """Identifier of the selected section, or ``None``."""
        row = self.list.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row][0]
        return None

    def item_text(self, section_id: str) -> str:
        """Return the list item text of one section."""
        for index, (candidate, _) in enumerate(self._items):
            if candidate == section_id:
                return self.list.item(index).text()
        raise KeyError(f"Unknown settings section '{section_id}'.")

    def row_for(self, section_id: str) -> int:
        """Return the list row of one section."""
        for index, (candidate, _) in enumerate(self._items):
            if candidate == section_id:
                return index
        raise KeyError(f"Unknown settings section '{section_id}'.")

    # -- Operations -------------------------------------------------------

    def set_current(self, section_id: str) -> None:
        """Select one section without emitting :attr:`section_changed`."""
        row = self.row_for(section_id)
        self._loading = True
        try:
            self.list.setCurrentRow(row)
        finally:
            self._loading = False

    def _on_row_changed(self, row: int) -> None:
        if self._loading or row < 0:
            return
        if row >= len(self._items):
            return
        self.section_changed.emit(self._items[row][0])
