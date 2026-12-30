"""The seven primary pages of MediaHub.

Each page module is independent and uses the shared building blocks from
:mod:`app.ui.pages.base`.  Pages never set colours; the style sheet from
:mod:`app.ui.theme_application` styles them through semantic tokens.
"""

from __future__ import annotations

from app.ui.pages.anime_page import ANIME_SECTIONS, AnimePage
from app.ui.pages.base import (
    BasePage,
    ChipBar,
    GenrePlaceholder,
    NoticeBanner,
    PageHeader,
    ResultsArea,
    SearchEntry,
    SectionCard,
)
from app.ui.pages.discover_page import (
    DISCOVER_CATEGORIES,
    DISCOVER_PLACEHOLDER_FILTERS,
    DiscoverPage,
)
from app.ui.pages.home_page import HOME_SECTION_TITLES, HOME_SECTIONS, HomePage
from app.ui.pages.manga_page import MANGA_SECTIONS, MangaPage
from app.ui.pages.movie_page import MOVIE_SECTIONS, MoviePage
from app.ui.pages.novels_page import NOVEL_SECTIONS, NovelsPage
from app.ui.pages.tv_series_page import TV_SERIES_SECTIONS, TvSeriesPage

__all__ = [
    "ANIME_SECTIONS",
    "AnimePage",
    "BasePage",
    "ChipBar",
    "DISCOVER_CATEGORIES",
    "DISCOVER_PLACEHOLDER_FILTERS",
    "DiscoverPage",
    "GenrePlaceholder",
    "HOME_SECTIONS",
    "HOME_SECTION_TITLES",
    "HomePage",
    "MANGA_SECTIONS",
    "MangaPage",
    "MOVIE_SECTIONS",
    "MoviePage",
    "NOVEL_SECTIONS",
    "NoticeBanner",
    "NovelsPage",
    "PageHeader",
    "ResultsArea",
    "SearchEntry",
    "SectionCard",
    "TV_SERIES_SECTIONS",
    "TvSeriesPage",
]
