"""Discover page: search and filter structure for the future Discover stage."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ui.pages.base import BasePage, GenrePlaceholder

DISCOVER_CATEGORIES: tuple[str, ...] = (
    "All categories",
    "Anime",
    "Movie",
    "TV Series",
    "Manga / Manhwa",
    "Novel",
)
"""Content categories of the Discover page."""

DISCOVER_PLACEHOLDER_FILTERS: tuple[str, ...] = (
    "Year",
    "Language",
    "Rating",
    "Popularity",
    "Status (ongoing / completed)",
    "Source",
)
"""Filter placeholders.  Each is disabled until its backend exists."""


class DiscoverPage(BasePage):
    """Discover page with search, category, genre and filter placeholders."""

    page_id = "discover"
    title = "Discover"
    subtitle = "Search and filter titles across your sources."

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "Discovery is not connected to any source yet. The search field and filters "
            "are placeholders for the Discover and Metadata stage."
        )

        self.search_field = QLineEdit(self.content)
        self.search_field.setObjectName("searchField")
        self.search_field.setPlaceholderText("Search titles... (available in a later version)")
        self.search_field.setAccessibleName("Universal search")
        self.search_field.setEnabled(False)
        self.search_field.setToolTip("Search is available in a later version.")
        self.search_button = QPushButton("Search", self.content)
        self.search_button.setObjectName("searchButton")
        self.search_button.setEnabled(False)
        self.search_button.setToolTip("Search is available in a later version.")
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        search_row.addWidget(self.search_field, 1)
        search_row.addWidget(self.search_button)
        self.content_layout.addLayout(search_row)

        # Content category selection.
        category_row = QHBoxLayout()
        category_row.setSpacing(8)
        category_label = QLabel("Content category", self.content)
        category_label.setObjectName("filterLabel")
        self.category_combo = QComboBox(self.content)
        self.category_combo.setObjectName("categoryCombo")
        self.category_combo.addItems(list(DISCOVER_CATEGORIES))
        self.category_combo.setAccessibleName("Content category")
        self.category_combo.setEnabled(False)
        self.category_combo.setToolTip("Category filtering is available in a later version.")
        self.category_combo.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        category_row.addWidget(category_label)
        category_row.addWidget(self.category_combo)
        category_row.addStretch(1)
        self.content_layout.addLayout(category_row)

        # Filter placeholders.
        filters_frame = QFrame(self.content)
        filters_frame.setObjectName("settingsGroup")
        filters_layout = QGridLayout(filters_frame)
        filters_layout.setContentsMargins(16, 14, 16, 14)
        filters_layout.setHorizontalSpacing(12)
        filters_layout.setVerticalSpacing(8)
        self.filter_combos: dict[str, QComboBox] = {}
        for index, name in enumerate(DISCOVER_PLACEHOLDER_FILTERS):
            label = QLabel(name, filters_frame)
            label.setObjectName("filterLabel")
            combo = QComboBox(filters_frame)
            combo.setObjectName("filterCombo")
            combo.addItem("Any")
            combo.setAccessibleName(name)
            combo.setEnabled(False)
            combo.setToolTip("This filter is available in a later version.")
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.filter_combos[name] = combo
            filters_layout.addWidget(label, index, 0)
            filters_layout.addWidget(combo, index, 1)
        note = QLabel(
            "Year, language, rating, popularity, status and source filters are placeholders. "
            "They are enabled with the Discover backend.",
            filters_frame,
        )
        note.setObjectName("emptyState")
        note.setWordWrap(True)
        self.filters_note = note
        filters_layout.addWidget(note, len(DISCOVER_PLACEHOLDER_FILTERS), 0, 1, 2)
        self.content_layout.addWidget(filters_frame)

        # Genre area.
        self.genre_area = GenrePlaceholder(parent=self.content)
        self.content_layout.addWidget(self.genre_area)

        # Results area.
        self.results_frame = QFrame(self.content)
        self.results_frame.setObjectName("resultsArea")
        results_layout = QVBoxLayout(self.results_frame)
        results_layout.setContentsMargins(16, 14, 16, 14)
        results_layout.setSpacing(6)
        self.results_title = QLabel("Results", self.results_frame)
        self.results_title.setObjectName("sectionTitle")
        self.results_empty = QLabel(
            "No search has been run yet. Results will appear here when discovery is added.",
            self.results_frame,
        )
        self.results_empty.setObjectName("emptyState")
        self.results_empty.setWordWrap(True)
        results_layout.addWidget(self.results_title)
        results_layout.addWidget(self.results_empty)
        self.content_layout.addWidget(self.results_frame)

    @property
    def filter_names(self) -> tuple[str, ...]:
        """Names of the placeholder filters in display order."""
        return tuple(self.filter_combos)
