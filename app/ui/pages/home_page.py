"""Home page: an overview of the library with meaningful empty states."""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QWidget

from app.ui.pages.base import BasePage, SectionCard

HOME_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "Continue Watching / Reading",
        "Nothing to continue yet. Start watching or reading and your progress will appear here.",
    ),
    (
        "Recently Watched / Read",
        "Recently viewed items will appear here.",
    ),
    (
        "Watchlist / Reading List",
        "Your watchlist is empty. Titles you save for later will appear here.",
    ),
    (
        "Favourites",
        "You have no favourites yet. Titles you mark as favourite will appear here.",
    ),
    (
        "Most Watched Today",
        "No watch statistics yet. Statistics are added together with playback.",
    ),
    (
        "Most Watched This Week",
        "No watch statistics yet. Statistics are added together with playback.",
    ),
    (
        "Most Watched This Month",
        "No watch statistics yet. Statistics are added together with playback.",
    ),
    (
        "Trending Anime",
        "No trending data yet. Trending lists are added in the Discover stage.",
    ),
    (
        "Trending Movies",
        "No trending data yet. Trending lists are added in the Discover stage.",
    ),
    (
        "Trending TV Series",
        "No trending data yet. Trending lists are added in the Discover stage.",
    ),
    (
        "Trending Manga / Manhwa",
        "No trending data yet. Trending lists are added in the Discover stage.",
    ),
    (
        "Trending Novels",
        "No trending data yet. Trending lists are added in the Discover stage.",
    ),
    (
        "Recently Added",
        "Recently added titles will appear here.",
    ),
    (
        "Upcoming Releases",
        "No upcoming releases yet. Release data is added in a later version.",
    ),
    (
        "Background Task Status",
        "No background tasks are running. Background tasks are added in a later version.",
    ),
)
"""The Home page sections in display order: ``(title, empty_state_text)``."""

HOME_SECTION_TITLES: tuple[str, ...] = tuple(title for title, _ in HOME_SECTIONS)
"""Titles of the Home page sections in display order."""


class HomePage(BasePage):
    """The Home page with the fourteen overview sections and task status."""

    page_id = "home"
    title = "Home"
    subtitle = "Your library at a glance. Sections fill as features arrive."

    COLUMNS = 2

    def build_content(self) -> None:
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        self.section_cards: dict[str, SectionCard] = {}
        for index, (heading, empty_text) in enumerate(HOME_SECTIONS):
            card = SectionCard(heading, empty_text, parent=self.content)
            self.section_cards[heading] = card
            grid.addWidget(card, index // self.COLUMNS, index % self.COLUMNS)
        for column in range(self.COLUMNS):
            grid.setColumnStretch(column, 1)
        self.content_layout.addLayout(grid)
