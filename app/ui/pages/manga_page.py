"""Manga / Manhwa page: section navigation, genre filter area and results area."""

from __future__ import annotations

from app.ui.pages.base import BasePage, ChipBar, GenrePlaceholder, ResultsArea, SearchEntry

MANGA_SECTIONS: tuple[str, ...] = (
    "All",
    "Latest",
    "Most Popular",
    "Highest Rated",
    "Recently Updated",
    "Ongoing",
    "Completed",
)
"""Manga / Manhwa sections in display order."""


class MangaPage(BasePage):
    """Manga / Manhwa page prepared for a future reader."""

    page_id = "manga"
    title = "Manga / Manhwa"
    subtitle = "Browse manga and manhwa from your library and connected sources."

    SECTIONS = MANGA_SECTIONS

    def build_content(self) -> None:
        self.notice = self.add_notice(
            "No manga source is connected yet. The manga reader and chapter lists "
            "arrive in a later version."
        )
        self.section_bar = ChipBar(self.SECTIONS, parent=self.content)
        self.section_bar.selection_changed.connect(self._on_section_changed)
        self.content_layout.addWidget(self.section_bar)
        self.genre_area = GenrePlaceholder(parent=self.content)
        self.content_layout.addWidget(self.genre_area)
        self.search_entry = SearchEntry(
            "Search manga and manhwa (available in a later version)", parent=self.content
        )
        self.content_layout.addWidget(self.search_entry)
        self.results_area = ResultsArea(
            "Manga / Manhwa", self._empty_text(self.section_bar.current_label), parent=self.content
        )
        self.content_layout.addWidget(self.results_area)

    @property
    def current_section(self) -> str:
        """The selected section label."""
        return self.section_bar.current_label

    def _empty_text(self, section: str) -> str:
        return (
            f"No manga or manhwa in the '{section}' section yet. "
            "The manga reader arrives in a later version."
        )

    def _on_section_changed(self, section: str) -> None:
        self.results_area.set_empty_text(self._empty_text(section))
