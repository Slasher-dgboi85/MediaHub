"""Anime page: section navigation and an empty results area."""

from __future__ import annotations

from app.ui.pages.base import BasePage, ChipBar, ResultsArea, SearchEntry

ANIME_SECTIONS: tuple[str, ...] = (
    "All Anime",
    "Latest",
    "Most Popular",
    "Highest Rated",
    "Recently Updated",
    "Ongoing",
    "Completed",
)
"""Anime sections in display order."""


class AnimePage(BasePage):
    """Anime page with section chips, a search entry point and results area."""

    page_id = "anime"
    title = "Anime"
    subtitle = "Browse anime titles from your library and connected sources."

    SECTIONS = ANIME_SECTIONS

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "No anime source is connected yet. Anime listings, filtering and "
            "playback arrive in later versions."
        )
        self.section_bar = ChipBar(self.SECTIONS, parent=self.content)
        self.section_bar.selection_changed.connect(self._on_section_changed)
        self.content_layout.addWidget(self.section_bar)
        self.search_entry = SearchEntry(
            "Search anime (available in a later version)", parent=self.content
        )
        self.content_layout.addWidget(self.search_entry)
        self.results_area = ResultsArea("Anime", self._empty_text(self.section_bar.current_label), parent=self.content)
        self.content_layout.addWidget(self.results_area)

    @property
    def current_section(self) -> str:
        """The selected section label."""
        return self.section_bar.current_label

    def _empty_text(self, section: str) -> str:
        return f"No anime in the '{section}' section yet. Anime listings arrive in a later version."

    def _on_section_changed(self, section: str) -> None:
        self.results_area.set_empty_text(self._empty_text(section))
