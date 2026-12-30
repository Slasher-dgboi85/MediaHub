"""Novels page: section navigation, genre filter area and results area."""

from __future__ import annotations

from app.ui.pages.base import BasePage, ChipBar, GenrePlaceholder, ResultsArea, SearchEntry

NOVEL_SECTIONS: tuple[str, ...] = (
    "All Novels",
    "Latest",
    "Most Popular",
    "Highest Rated",
    "Recently Updated",
    "Ongoing",
    "Completed",
)
"""Novels sections in display order."""


class NovelsPage(BasePage):
    """Novels page prepared for a future novel reader."""

    page_id = "novels"
    title = "Novels"
    subtitle = "Browse novels from your library and connected sources."

    SECTIONS = NOVEL_SECTIONS

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "No novel source is connected yet. The novel reader and narration "
            "arrive in later versions."
        )
        self.section_bar = ChipBar(self.SECTIONS, parent=self.content)
        self.section_bar.selection_changed.connect(self._on_section_changed)
        self.content_layout.addWidget(self.section_bar)
        self.genre_area = GenrePlaceholder(parent=self.content)
        self.content_layout.addWidget(self.genre_area)
        self.search_entry = SearchEntry(
            "Search novels (available in a later version)", parent=self.content
        )
        self.content_layout.addWidget(self.search_entry)
        self.results_area = ResultsArea("Novels", self._empty_text(self.section_bar.current_label), parent=self.content)
        self.content_layout.addWidget(self.results_area)

    @property
    def current_section(self) -> str:
        """The selected section label."""
        return self.section_bar.current_label

    def _empty_text(self, section: str) -> str:
        return (
            f"No novels in the '{section}' section yet. "
            "The novel reader and narration arrive in later versions."
        )

    def _on_section_changed(self, section: str) -> None:
        self.results_area.set_empty_text(self._empty_text(section))
