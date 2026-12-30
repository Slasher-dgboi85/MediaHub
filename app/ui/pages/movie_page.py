"""Movie page: section navigation, genre filter area and results area."""

from __future__ import annotations

from app.ui.pages.base import BasePage, ChipBar, GenrePlaceholder, ResultsArea, SearchEntry

MOVIE_SECTIONS: tuple[str, ...] = (
    "All Movies",
    "Latest",
    "Most Popular",
    "Highest Rated",
    "Recently Added",
)
"""Movie sections in display order."""


class MoviePage(BasePage):
    """Movie page with section chips, genre filter area and search entry point."""

    page_id = "movie"
    title = "Movie"
    subtitle = "Browse movies from your library and connected sources."

    SECTIONS = MOVIE_SECTIONS

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "No movie source is connected yet. Movie listings, filtering and "
            "playback arrive in later versions."
        )
        self.section_bar = ChipBar(self.SECTIONS, parent=self.content)
        self.section_bar.selection_changed.connect(self._on_section_changed)
        self.content_layout.addWidget(self.section_bar)
        self.genre_area = GenrePlaceholder(parent=self.content)
        self.content_layout.addWidget(self.genre_area)
        self.search_entry = SearchEntry(
            "Search movies (available in a later version)", parent=self.content
        )
        self.content_layout.addWidget(self.search_entry)
        self.results_area = ResultsArea("Movies", self._empty_text(self.section_bar.current_label), parent=self.content)
        self.content_layout.addWidget(self.results_area)

    @property
    def current_section(self) -> str:
        """The selected section label."""
        return self.section_bar.current_label

    def _empty_text(self, section: str) -> str:
        return f"No movies in the '{section}' section yet. Movie listings arrive in a later version."

    def _on_section_changed(self, section: str) -> None:
        self.results_area.set_empty_text(self._empty_text(section))
