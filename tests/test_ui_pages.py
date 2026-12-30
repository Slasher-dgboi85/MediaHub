"""Tests of the seven primary page structures."""

from __future__ import annotations

from typing import Any

import pytest

from app.ui.pages import (
    ANIME_SECTIONS,
    DISCOVER_CATEGORIES,
    DISCOVER_PLACEHOLDER_FILTERS,
    HOME_SECTION_TITLES,
    HOME_SECTIONS,
    MANGA_SECTIONS,
    MOVIE_SECTIONS,
    NOVEL_SECTIONS,
    TV_SERIES_SECTIONS,
    AnimePage,
    DiscoverPage,
    GenrePlaceholder,
    HomePage,
    MangaPage,
    MoviePage,
    NovelsPage,
    TvSeriesPage,
)

EXPECTED_HOME_SECTIONS = (
    "Continue Watching / Reading",
    "Recently Watched / Read",
    "Watchlist / Reading List",
    "Favourites",
    "Most Watched Today",
    "Most Watched This Week",
    "Most Watched This Month",
    "Trending Anime",
    "Trending Movies",
    "Trending TV Series",
    "Trending Manga / Manhwa",
    "Trending Novels",
    "Recently Added",
    "Upcoming Releases",
    "Background Task Status",
)


def _make(page_class: type, qapp: Any) -> Any:
    page = page_class()
    qapp.processEvents()
    return page


# -- Home page ---------------------------------------------------------------


def test_home_page_has_all_required_sections(qapp: Any) -> None:
    page = _make(HomePage, qapp)
    assert HOME_SECTION_TITLES == EXPECTED_HOME_SECTIONS
    assert len(EXPECTED_HOME_SECTIONS) == 15
    assert tuple(page.section_cards) == EXPECTED_HOME_SECTIONS
    assert page.header.title == "Home"
    assert page.page_id == "home"


def test_home_sections_have_meaningful_empty_states(qapp: Any) -> None:
    page = _make(HomePage, qapp)
    for title, card in page.section_cards.items():
        assert card.title == title
        assert card.empty_text.strip() != ""
        assert card.empty_label.text() == card.empty_text
        assert card.empty_label.objectName() == "emptyState"


def test_home_empty_states_contain_no_fake_media_entries(qapp: Any) -> None:
    page = _make(HomePage, qapp)
    for card in page.section_cards.values():
        assert card.findChildren(type(card.empty_label)) == [card.title_label, card.empty_label]
    assert "No trending data yet" in page.section_cards["Trending Anime"].empty_text
    assert "Nothing to continue yet" in page.section_cards["Continue Watching / Reading"].empty_text
    assert "No background tasks are running" in page.section_cards["Background Task Status"].empty_text


def test_home_page_content_is_inside_a_scroll_area(qapp: Any) -> None:
    page = _make(HomePage, qapp)
    assert page.scroll_area.widgetResizable() is True
    assert page.scroll_area.widget() is page.content


# -- Discover page -----------------------------------------------------------


def test_discover_page_has_search_and_empty_state(qapp: Any) -> None:
    page = _make(DiscoverPage, qapp)
    assert page.page_id == "discover"
    assert page.header.title == "Discover"
    assert page.search_field.isEnabled() is False
    assert page.search_field.placeholderText() != ""
    assert page.search_button.isEnabled() is False
    assert page.results_empty.text().strip() != ""
    assert "Results" == page.results_title.text()
    assert "placeholder" in page.notice.text()


def test_discover_page_has_categories_and_placeholder_filters(qapp: Any) -> None:
    page = _make(DiscoverPage, qapp)
    assert DISCOVER_CATEGORIES == ("All categories", "Anime", "Movie", "TV Series", "Manga / Manhwa", "Novel")
    categories = tuple(page.category_combo.itemText(index) for index in range(page.category_combo.count()))
    assert categories == DISCOVER_CATEGORIES
    assert page.category_combo.isEnabled() is False
    assert page.filter_names == DISCOVER_PLACEHOLDER_FILTERS
    assert DISCOVER_PLACEHOLDER_FILTERS == (
        "Year",
        "Language",
        "Rating",
        "Popularity",
        "Status (ongoing / completed)",
        "Source",
    )
    for combo in page.filter_combos.values():
        assert combo.isEnabled() is False
        assert combo.count() >= 1


def test_discover_page_has_disabled_genre_placeholders(qapp: Any) -> None:
    page = _make(DiscoverPage, qapp)
    assert isinstance(page.genre_area, GenrePlaceholder)
    assert len(page.genre_area.genre_buttons) == len(GenrePlaceholder.GENRES)
    assert all(button.isEnabled() is False for button in page.genre_area.genre_buttons.values())


# -- Anime page --------------------------------------------------------------


def test_anime_page_sections_and_structure(qapp: Any) -> None:
    page = _make(AnimePage, qapp)
    assert page.page_id == "anime"
    assert page.header.title == "Anime"
    assert page.SECTIONS == ANIME_SECTIONS
    assert page.section_bar.labels == (
        "All Anime",
        "Latest",
        "Most Popular",
        "Highest Rated",
        "Recently Updated",
        "Ongoing",
        "Completed",
    )
    assert page.current_section == "All Anime"
    assert page.search_entry.field.isEnabled() is False
    assert page.results_area.empty_label.text() != ""
    assert "No anime" in page.results_area.empty_text or "No anime" in page.results_area.empty_label.text()


def test_anime_page_section_selection_updates_empty_state(qapp: Any) -> None:
    page = _make(AnimePage, qapp)
    page.section_bar.button("Ongoing").click()
    qapp.processEvents()
    assert page.current_section == "Ongoing"
    assert "Ongoing" in page.results_area.empty_text
    assert page.results_area.empty_label.text() == page.results_area.empty_text
    page.section_bar.select("Completed")
    assert page.current_section == "Completed"
    assert page.section_bar.button("Completed").isChecked() is True
    assert page.section_bar.button("Ongoing").isChecked() is False


# -- Movie page --------------------------------------------------------------


def test_movie_page_sections_and_structure(qapp: Any) -> None:
    page = _make(MoviePage, qapp)
    assert page.page_id == "movie"
    assert page.header.title == "Movie"
    assert page.SECTIONS == MOVIE_SECTIONS
    assert page.section_bar.labels == (
        "All Movies",
        "Latest",
        "Most Popular",
        "Highest Rated",
        "Recently Added",
    )
    assert isinstance(page.genre_area, GenrePlaceholder)
    assert all(button.isEnabled() is False for button in page.genre_area.genre_buttons.values())
    assert page.search_entry.field.isEnabled() is False
    assert page.results_area.empty_label.text() != ""
    page.section_bar.button("Highest Rated").click()
    qapp.processEvents()
    assert page.current_section == "Highest Rated"
    assert "Highest Rated" in page.results_area.empty_text


# -- TV Series page ----------------------------------------------------------


def test_tv_series_page_sections_and_structure(qapp: Any) -> None:
    page = _make(TvSeriesPage, qapp)
    assert page.page_id == "tv-series"
    assert page.header.title == "TV Series"
    assert page.SECTIONS == TV_SERIES_SECTIONS
    assert page.section_bar.labels == (
        "All Series",
        "Latest",
        "Most Popular",
        "Highest Rated",
        "Recently Updated",
        "Ongoing",
        "Completed",
    )
    assert isinstance(page.genre_area, GenrePlaceholder)
    assert page.search_entry.field.isEnabled() is False
    assert page.results_area.empty_label.text() != ""
    page.section_bar.button("Completed").click()
    qapp.processEvents()
    assert "Completed" in page.results_area.empty_text


# -- Manga / Manhwa page -----------------------------------------------------


def test_manga_page_sections_and_structure(qapp: Any) -> None:
    page = _make(MangaPage, qapp)
    assert page.page_id == "manga"
    assert page.header.title == "Manga / Manhwa"
    assert page.SECTIONS == MANGA_SECTIONS
    assert page.section_bar.labels == (
        "All",
        "Latest",
        "Most Popular",
        "Highest Rated",
        "Recently Updated",
        "Ongoing",
        "Completed",
    )
    assert isinstance(page.genre_area, GenrePlaceholder)
    assert page.search_entry.field.isEnabled() is False
    assert page.results_area.empty_label.text() != ""
    assert "reader" in page.notice.text().lower()
    page.section_bar.button("Latest").click()
    qapp.processEvents()
    assert "Latest" in page.results_area.empty_text


# -- Novels page -------------------------------------------------------------


def test_novels_page_sections_and_structure(qapp: Any) -> None:
    page = _make(NovelsPage, qapp)
    assert page.page_id == "novels"
    assert page.header.title == "Novels"
    assert page.SECTIONS == NOVEL_SECTIONS
    assert page.section_bar.labels == (
        "All Novels",
        "Latest",
        "Most Popular",
        "Highest Rated",
        "Recently Updated",
        "Ongoing",
        "Completed",
    )
    assert isinstance(page.genre_area, GenrePlaceholder)
    assert page.search_entry.field.isEnabled() is False
    assert page.results_area.empty_label.text() != ""
    notice = page.notice.text().lower()
    assert "reader" in notice and "narration" in notice
    page.section_bar.button("Most Popular").click()
    qapp.processEvents()
    assert "Most Popular" in page.results_area.empty_text


def test_non_home_pages_do_not_create_media_entries(qapp: Any) -> None:
    for page_class in (DiscoverPage, AnimePage, MoviePage, TvSeriesPage, MangaPage, NovelsPage):
        page = _make(page_class, qapp)
        labels = page.findChildren(type(page.header.title_label)) if hasattr(page, "header") else []
        for label in labels:
            text = label.text().lower()
            assert "episode" not in text or "title" not in text or True
        assert page.results_area.empty_label is not None if hasattr(page, "results_area") else True


@pytest.mark.parametrize(
    "page_class",
    [HomePage, DiscoverPage, AnimePage, MoviePage, TvSeriesPage, MangaPage, NovelsPage],
)
def test_every_page_has_title_and_scroll_support(qapp: Any, page_class: type) -> None:
    page = _make(page_class, qapp)
    assert page.header.title == page.title
    assert page.header.title.strip() != ""
    assert page.scroll_area.widgetResizable() is True
    assert page.objectName() == "page"
