"""TV Series page: section navigation, genre filter area and results area."""

from __future__ import annotations

from app.ui.pages.base import BasePage, ChipBar, GenrePlaceholder, ResultsArea, SearchEntry

TV_SERIES_SECTIONS: tuple[str, ...] = (
    "All Series",
    "Latest",
    "Most Popular",
    "Highest Rated",
    "Recently Updated",
    "Ongoing",
    "Completed",
)
"""TV Series sections in display order."""


class TvSeriesPage(BasePage):
    """TV Series page with section chips, genre filter area and search entry point."""

    page_id = "tv-series"
    title = "TV Series"
    subtitle = "Browse TV series from your library and connected sources."

    SECTIONS = TV_SERIES_SECTIONS

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "No TV series source is connected yet. Series listings, filtering and "
            "playback arrive in later versions."
        )
        self.section_bar = ChipBar(self.SECTIONS, parent=self.content)
        self.section_bar.selection_changed.connect(self._on_section_changed)
        self.content_layout.addWidget(self.section_bar)
        self.genre_area = GenrePlaceholder(parent=self.content)
        self.content_layout.addWidget(self.genre_area)
        self.search_entry = SearchEntry(
            "Search TV series (available in a later version)", parent=self.content
        )
        self.content_layout.addWidget(self.search_entry)
        self.results_area = ResultsArea("Series", self._empty_text(self.section_bar.current_label), parent=self.content)
        self.content_layout.addWidget(self.results_area)

    @property
    def current_section(self) -> str:
        """The selected section label."""
        return self.section_bar.current_label

    def _empty_text(self, section: str) -> str:
        return f"No series in the '{section}' section yet. Series listings arrive in a later version."

    def _on_section_changed(self, section: str) -> None:
        self.results_area.set_empty_text(self._empty_text(section))
