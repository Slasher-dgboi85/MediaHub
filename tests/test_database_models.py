"""Tests for the database models: CRUD, relationships, rules and persistence."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DatabaseError, DuplicateRecordError
from app.database import (
    Bookmark,
    CURRENT_SCHEMA_VERSION,
    Database,
    LibraryItem,
    LibraryStatus,
    MediaType,
    ReadingProgress,
    Source,
    Title,
    TitleSource,
    TitleStatus,
    UserSetting,
    WatchProgress,
)


def _make_title(session: Session, **overrides: object) -> Title:
    values: dict[str, object] = {"title": "Fullmetal Alchemist", "media_type": MediaType.ANIME}
    values.update(overrides)
    title = Title(**values)  # type: ignore[arg-type]
    session.add(title)
    session.flush()
    return title


def _make_source(session: Session, name: str = "AniWatch", url: str = "https://aniwatch.example/", **overrides: object) -> Source:
    values: dict[str, object] = {"name": name, "base_url": url, "supported_media": ["anime"]}
    values.update(overrides)
    source = Source(**values)  # type: ignore[arg-type]
    session.add(source)
    session.flush()
    return source


# -- Title ----------------------------------------------------------------------


def test_title_create_read_update_delete(session: Session) -> None:
    title = Title(
        title="  Spirited Away  ",
        original_title="千と千尋の神隠し",
        description="A young girl enters a world of spirits.",
        media_type=MediaType.MOVIE,
        release_year=2001,
        status=TitleStatus.COMPLETED,
        language="ja",
        cover_url="https://example.test/covers/spirited-away.jpg",
        rating=8.6,
    )
    session.add(title)
    session.flush()
    title_id = title.id

    assert title.title == "Spirited Away"  # surrounding spaces are removed
    assert title.created_at is not None
    assert title.updated_at is not None
    assert title.created_at.tzinfo is None  # stored as UTC without time zone

    loaded = session.get(Title, title_id)
    assert loaded is not None
    assert loaded.original_title == "千と千尋の神隠し"
    assert loaded.media_type is MediaType.MOVIE
    assert loaded.status is TitleStatus.COMPLETED
    assert loaded.rating == pytest.approx(8.6)

    time.sleep(0.01)
    loaded.rating = 9.0
    session.flush()
    assert loaded.rating == pytest.approx(9.0)
    assert loaded.updated_at > loaded.created_at

    session.delete(loaded)
    session.flush()
    assert session.get(Title, title_id) is None


def test_title_optional_fields_can_be_empty(session: Session) -> None:
    title = _make_title(session, title="Minimal title", media_type=MediaType.NOVEL)

    assert title.original_title is None
    assert title.description is None
    assert title.release_year is None
    assert title.status is None
    assert title.language is None
    assert title.cover_url is None
    assert title.rating is None


def test_title_empty_text_is_rejected(session: Session) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        Title(title="   ", media_type=MediaType.ANIME)


def test_title_invalid_rating_is_rejected_by_database(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Title(title="Too good", media_type=MediaType.ANIME, rating=12.5))

    assert "database rule" in str(caught.value)


def test_title_release_year_out_of_range_is_rejected(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Title(title="Too old", media_type=MediaType.MOVIE, release_year=1500))

    assert "database rule" in str(caught.value)


def test_title_unknown_media_type_is_rejected(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Title(title="Strange type", media_type="cartoon"))  # type: ignore[arg-type]

    assert "database rule" in str(caught.value)


def test_title_missing_required_values_are_rejected(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Title(title=None, media_type=MediaType.ANIME))  # type: ignore[arg-type]

    assert "required value is missing" in str(caught.value)


def test_all_media_types_can_be_stored(session: Session) -> None:
    for index, media_type in enumerate(MediaType):
        _make_title(session, title=f"Title {index}", media_type=media_type)

    stored = session.scalars(select(Title.media_type)).all()
    assert set(stored) == set(MediaType)


# -- Source and TitleSource --------------------------------------------------------


def test_source_create_and_retrieve(session: Session) -> None:
    source = Source(
        name="  AniWatch  ",
        base_url=" https://aniwatchtv.example/ ",
        supported_media=[MediaType.ANIME.value],
        priority=10,
    )
    session.add(source)
    session.flush()

    assert source.name == "AniWatch"
    assert source.base_url == "https://aniwatchtv.example/"
    assert source.enabled is True  # enabled by default
    assert source.supported_media == ["anime"]
    assert source.priority == 10
    assert source.created_at is not None
    assert source.updated_at is not None

    loaded = session.scalars(select(Source).where(Source.name == "AniWatch")).one()
    assert loaded.id == source.id
    assert loaded.supported_media == ["anime"]


def test_source_defaults(session: Session) -> None:
    source = Source(name="Bare source", base_url="https://bare.example/")
    session.add(source)
    session.flush()

    assert source.enabled is True
    assert source.supported_media == []
    assert source.priority == 0


def test_source_duplicate_name_or_url_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        session.add(Source(name="First", base_url="https://first.example/"))

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(Source(name="First", base_url="https://different.example/"))

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(Source(name="Second", base_url="https://first.example/"))

    with database.session_scope() as session:
        assert session.scalars(select(Source.name)).all() == ["First"]


def test_source_refuses_empty_name_or_url(session: Session) -> None:
    with pytest.raises(ValueError, match="Source name"):
        Source(name=" ", base_url="https://example.test/")
    with pytest.raises(ValueError, match="Base URL"):
        Source(name="Name", base_url="")


def test_source_refuses_unknown_media_category(session: Session) -> None:
    with pytest.raises(ValueError, match="Unsupported media category"):
        Source(name="Name", base_url="https://example.test/", supported_media=["anime", "podcast"])


def test_title_source_links_title_and_source(session: Session) -> None:
    title = _make_title(session)
    source = _make_source(session)
    link = TitleSource(
        title=title,
        source=source,
        external_id="fma-brotherhood",
        external_url="https://aniwatch.example/anime/fma-brotherhood",
        external_title="Fullmetal Alchemist: Brotherhood",
    )
    session.add(link)
    session.flush()

    assert link.title is title
    assert link.source is source
    assert title.source_links == [link]
    assert source.title_links == [link]
    assert link.last_checked_at is None


def test_one_title_can_have_links_to_several_sources(session: Session) -> None:
    title = _make_title(session)
    first = _make_source(session, "Source A", "https://a.example/")
    second = _make_source(session, "Source B", "https://b.example/")
    session.add_all(
        [
            TitleSource(title=title, source=first, external_url="https://a.example/t/1", external_title="T1"),
            TitleSource(title=title, source=second, external_url="https://b.example/t/1", external_title="T1"),
        ]
    )
    session.flush()

    assert {link.source.name for link in title.source_links} == {"Source A", "Source B"}


def test_duplicate_title_source_mapping_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
        other_title = _make_title(session, title="Other title")
        source = _make_source(session)
        session.add(
            TitleSource(
                title=title,
                source=source,
                external_id="ext-1",
                external_url="https://aniwatch.example/anime/one",
                external_title="One",
            )
        )

    # Same external URL on the same source (even for another title).
    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(
                TitleSource(
                    title_id=other_title.id,
                    source_id=source.id,
                    external_id="ext-other",
                    external_url="https://aniwatch.example/anime/one",
                    external_title="One again",
                )
            )

    # Same external ID on the same source with a different URL.
    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(
                TitleSource(
                    title_id=other_title.id,
                    source_id=source.id,
                    external_id="ext-1",
                    external_url="https://aniwatch.example/anime/one-renamed",
                    external_title="One renamed",
                )
            )


def test_same_external_url_is_allowed_on_different_sources(session: Session) -> None:
    title = _make_title(session)
    first = _make_source(session, "Source A", "https://a.example/")
    second = _make_source(session, "Source B", "https://b.example/")
    session.add_all(
        [
            TitleSource(title=title, source=first, external_url="https://shared.example/t/1", external_title="T1"),
            TitleSource(title=title, source=second, external_url="https://shared.example/t/1", external_title="T1"),
        ]
    )
    session.flush()

    assert len(title.source_links) == 2


def test_deleting_title_removes_its_source_links(session: Session) -> None:
    title = _make_title(session)
    source = _make_source(session)
    link_id = TitleSource(title=title, source=source, external_url="https://aniwatch.example/x", external_title="X")
    session.add(link_id)
    session.flush()
    link_pk = link_id.id

    session.delete(title)
    session.flush()

    assert session.get(TitleSource, link_pk) is None
    assert session.get(Source, source.id) is not None  # the source stays


def test_title_source_requires_url_and_title() -> None:
    with pytest.raises(ValueError, match="External URL"):
        TitleSource(title_id=1, source_id=1, external_url=" ", external_title="X")
    with pytest.raises(ValueError, match="External title"):
        TitleSource(title_id=1, source_id=1, external_url="https://example.test/x", external_title="")


# -- Library ----------------------------------------------------------------------


def test_library_item_operations(session: Session) -> None:
    title = _make_title(session)
    item = LibraryItem(title=title, library_status=LibraryStatus.WATCHLIST)
    session.add(item)
    session.flush()

    assert item.title is title
    assert title.library_item is item
    assert item.is_favourite is False  # default
    assert item.user_rating is None
    assert item.date_added is not None
    assert item.updated_at is not None

    time.sleep(0.01)
    item.library_status = LibraryStatus.COMPLETED
    item.is_favourite = True
    item.user_rating = 9.5
    session.flush()

    loaded = session.get(LibraryItem, item.id)
    assert loaded is not None
    assert loaded.library_status is LibraryStatus.COMPLETED
    assert loaded.is_favourite is True
    assert loaded.user_rating == pytest.approx(9.5)
    assert loaded.updated_at > loaded.date_added

    session.delete(loaded)
    session.flush()
    assert session.get(LibraryItem, item.id) is None


def test_all_library_statuses_can_be_stored(session: Session) -> None:
    for status in LibraryStatus:
        title = _make_title(session, title=f"Title for {status.value}")
        session.add(LibraryItem(title=title, library_status=status))

    session.flush()
    assert set(session.scalars(select(LibraryItem.library_status)).all()) == set(LibraryStatus)


def test_duplicate_library_item_for_same_title_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
        session.add(LibraryItem(title=title, library_status=LibraryStatus.WATCHLIST))
    title_id = title.id

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(LibraryItem(title_id=title_id, library_status=LibraryStatus.READING_LIST))

    with database.session_scope() as session:
        items = session.scalars(select(LibraryItem)).all()
        assert len(items) == 1
        assert items[0].library_status is LibraryStatus.WATCHLIST


def test_library_item_rating_out_of_range_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
    title_id = title.id

    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(LibraryItem(title_id=title_id, library_status=LibraryStatus.COMPLETED, user_rating=-1))

    assert "database rule" in str(caught.value)


def test_library_item_unknown_status_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
    title_id = title.id

    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(LibraryItem(title_id=title_id, library_status="sleeping"))  # type: ignore[arg-type]

    assert "database rule" in str(caught.value)


def test_deleting_title_removes_its_library_item(session: Session) -> None:
    title = _make_title(session)
    item = LibraryItem(title=title, library_status=LibraryStatus.WATCHLIST)
    session.add(item)
    session.flush()
    item_id = item.id

    session.delete(title)
    session.flush()

    assert session.get(LibraryItem, item_id) is None


# -- Watch progress -----------------------------------------------------------------


def test_watch_progress_persistence(session: Session) -> None:
    title = _make_title(session)
    source = _make_source(session)
    progress = WatchProgress(
        title=title,
        source=source,
        episode_id="ep-01",
        position_seconds=125.5,
        duration_seconds=1440.0,
    )
    session.add(progress)
    session.flush()

    assert progress.completed is False
    assert progress.last_watched_at is not None
    assert progress.title is title
    assert progress.source is source

    first_seen = progress.last_watched_at
    time.sleep(0.01)
    progress.position_seconds = 700.0
    progress.completed = True
    session.flush()

    loaded = session.scalars(select(WatchProgress).where(WatchProgress.episode_id == "ep-01")).one()
    assert loaded.title_id == title.id
    assert loaded.source_id == source.id
    assert loaded.position_seconds == pytest.approx(700.0)
    assert loaded.duration_seconds == pytest.approx(1440.0)
    assert loaded.completed is True
    assert loaded.last_watched_at > first_seen


def test_watch_progress_defaults(session: Session) -> None:
    title = _make_title(session)
    progress = WatchProgress(title=title)
    session.add(progress)
    session.flush()

    assert progress.position_seconds == 0.0
    assert progress.duration_seconds is None
    assert progress.completed is False
    assert progress.source_id is None
    assert progress.episode_id is None


def test_duplicate_watch_progress_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
        source = _make_source(session)
        session.add(
            WatchProgress(title=title, source=source, episode_id="ep-01", position_seconds=10.0, duration_seconds=60.0)
        )
    title_id, source_id = title.id, source.id

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(
                WatchProgress(title_id=title_id, source_id=source_id, episode_id="ep-01", position_seconds=5.0)
            )

    with database.session_scope() as session:
        assert session.scalars(select(WatchProgress.position_seconds)).all() == [10.0]


def test_watch_progress_rejects_negative_values(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
    title_id = title.id

    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(WatchProgress(title_id=title_id, episode_id="ep-01", position_seconds=-3.0))

    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(WatchProgress(title_id=title_id, episode_id="ep-02", duration_seconds=-1.0))


def test_deleting_source_keeps_watch_progress_without_source(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session)
        source = _make_source(session)
        progress = WatchProgress(title=title, source=source, episode_id="ep-01", position_seconds=30.0)
        session.add(progress)
        session.flush()
        progress_id, source_id = progress.id, source.id

    with database.session_scope() as session:
        session.delete(session.get(Source, source_id))

    with database.session_scope() as session:
        loaded = session.get(WatchProgress, progress_id)
        assert loaded is not None
        assert loaded.source_id is None
        assert loaded.position_seconds == pytest.approx(30.0)


def test_deleting_title_removes_watch_progress(session: Session) -> None:
    title = _make_title(session)
    progress = WatchProgress(title=title, episode_id="ep-01", position_seconds=30.0)
    session.add(progress)
    session.flush()
    progress_id = progress.id

    session.delete(title)
    session.flush()

    assert session.get(WatchProgress, progress_id) is None


# -- Reading progress -------------------------------------------------------------


def test_reading_progress_persistence(session: Session) -> None:
    title = _make_title(session, title="One Piece", media_type=MediaType.MANGA)
    source = _make_source(session, "MangaTop", "https://manhuatop.example/", supported_media=["manga", "manhwa"])
    progress = ReadingProgress(
        title=title,
        source=source,
        chapter_id="ch-1044",
        page_number=12,
        reading_position=0.4,
    )
    session.add(progress)
    session.flush()

    assert progress.completed is False
    assert progress.last_read_at is not None

    progress.page_number = 15
    progress.completed = True
    session.flush()

    loaded = session.scalars(select(ReadingProgress).where(ReadingProgress.chapter_id == "ch-1044")).one()
    assert loaded.title.title == "One Piece"
    assert loaded.source.name == "MangaTop"
    assert loaded.page_number == 15
    assert loaded.reading_position == pytest.approx(0.4)
    assert loaded.completed is True
    assert loaded.last_read_at is not None


def test_reading_progress_defaults(session: Session) -> None:
    title = _make_title(session, title="A Novel", media_type=MediaType.NOVEL)
    progress = ReadingProgress(title=title)
    session.add(progress)
    session.flush()

    assert progress.chapter_id is None
    assert progress.page_number is None
    assert progress.reading_position is None
    assert progress.completed is False
    assert progress.source_id is None


def test_duplicate_reading_progress_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session, title="A Novel", media_type=MediaType.NOVEL)
        source = _make_source(session)
        session.add(ReadingProgress(title=title, source=source, chapter_id="ch-1", reading_position=100.0))
    title_id, source_id = title.id, source.id

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(ReadingProgress(title_id=title_id, source_id=source_id, chapter_id="ch-1", reading_position=5.0))


def test_reading_progress_rejects_negative_values(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session, title="A Novel", media_type=MediaType.NOVEL)
    title_id = title.id

    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(ReadingProgress(title_id=title_id, chapter_id="ch-1", page_number=-1))

    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(ReadingProgress(title_id=title_id, chapter_id="ch-2", reading_position=-0.5))


def test_deleting_source_keeps_reading_progress_without_source(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session, title="A Novel", media_type=MediaType.NOVEL)
        source = _make_source(session)
        progress = ReadingProgress(title=title, source=source, chapter_id="ch-1", page_number=3)
        session.add(progress)
        session.flush()
        progress_id, source_id = progress.id, source.id

    with database.session_scope() as session:
        session.delete(session.get(Source, source_id))

    with database.session_scope() as session:
        loaded = session.get(ReadingProgress, progress_id)
        assert loaded is not None
        assert loaded.source_id is None
        assert loaded.page_number == 3


# -- Bookmarks ------------------------------------------------------------------


def test_bookmark_operations(session: Session) -> None:
    title = _make_title(session, title="A Novel", media_type=MediaType.NOVEL)
    first = Bookmark(title=title, chapter_id="ch-3", name="Great scene")
    second = Bookmark(title=title, chapter_id="ch-5", reading_position=1200.0)
    session.add_all([first, second])
    session.flush()

    assert first.created_at is not None
    assert first.page_number is None
    assert second.name is None
    assert set(title.bookmarks) == {first, second}

    first.name = "Favourite scene"
    session.flush()
    assert session.get(Bookmark, first.id).name == "Favourite scene"  # type: ignore[union-attr]

    session.delete(second)
    session.flush()
    remaining = session.scalars(select(Bookmark).where(Bookmark.title_id == title.id)).all()
    assert [bookmark.id for bookmark in remaining] == [first.id]


def test_bookmark_rejects_negative_page(database: Database) -> None:
    with database.session_scope() as session:
        title = _make_title(session, title="A Manga", media_type=MediaType.MANGA)
    title_id = title.id

    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Bookmark(title_id=title_id, page_number=-2))

    assert "database rule" in str(caught.value)


def test_deleting_title_removes_bookmarks(session: Session) -> None:
    title = _make_title(session, title="A Manga", media_type=MediaType.MANGA)
    bookmark = Bookmark(title=title, chapter_id="ch-1", name="Later")
    session.add(bookmark)
    session.flush()
    bookmark_id = bookmark.id

    session.delete(title)
    session.flush()

    assert session.get(Bookmark, bookmark_id) is None


# -- User settings -------------------------------------------------------------


def test_user_setting_persistence(session: Session) -> None:
    setting = UserSetting(key=" reader.novel.font_size ", value="18")
    session.add(setting)
    session.flush()

    assert setting.key == "reader.novel.font_size"
    assert setting.updated_at is not None

    first_seen = setting.updated_at
    time.sleep(0.01)
    setting.value = "20"
    session.flush()

    loaded = session.scalars(select(UserSetting).where(UserSetting.key == "reader.novel.font_size")).one()
    assert loaded.value == "20"
    assert loaded.updated_at > first_seen
    session.delete(loaded)
    session.flush()
    assert session.scalars(select(UserSetting)).all() == []


def test_user_setting_duplicate_key_is_rejected(database: Database) -> None:
    with database.session_scope() as session:
        session.add(UserSetting(key="reader.theme", value="dark"))

    with pytest.raises(DuplicateRecordError):
        with database.session_scope() as session:
            session.add(UserSetting(key="reader.theme", value="light"))


def test_user_setting_allows_empty_value_and_refuses_empty_key(session: Session) -> None:
    setting = UserSetting(key="empty.value", value=None)
    session.add(setting)
    session.flush()
    assert setting.value is None

    with pytest.raises(ValueError, match="must not be empty"):
        UserSetting(key="  ", value="x")


# -- Foreign keys and persistence across reopening ------------------------------


def test_foreign_keys_are_enforced_for_all_child_tables(database: Database) -> None:
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(LibraryItem(title_id=4242, library_status=LibraryStatus.WATCHLIST))
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(WatchProgress(title_id=4242, episode_id="ep-1"))
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(ReadingProgress(title_id=4242, chapter_id="ch-1"))
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(Bookmark(title_id=4242, name="Lost"))
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(TitleSource(title_id=4242, source_id=4242, external_url="https://x.example/1", external_title="X"))
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(TitleSource(title_id=1, source_id=4242, external_url="https://x.example/2", external_title="X"))


def test_database_reopen_restores_all_saved_data(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    with first.session_scope() as session:
        title = _make_title(session, title="Reopened title", rating=7.5)
        source = _make_source(session)
        session.add(TitleSource(title=title, source=source, external_url="https://aniwatch.example/reopened", external_title="Reopened"))
        session.add(LibraryItem(title=title, library_status=LibraryStatus.CURRENTLY_WATCHING, is_favourite=True, user_rating=8.0))
        session.add(WatchProgress(title=title, source=source, episode_id="ep-3", position_seconds=321.0, duration_seconds=1500.0))
        session.add(ReadingProgress(title=title, source=source, chapter_id="ch-3", page_number=7))
        session.add(Bookmark(title=title, chapter_id="ch-3", page_number=7, name="Bookmark"))
        session.add(UserSetting(key="reader.font_size", value="18"))
        saved_title_id = title.id
    first.close()

    assert database_file.is_file()
    second = Database(database_file)
    try:
        assert second.initialize() == CURRENT_SCHEMA_VERSION
        with second.session_scope() as session:
            title = session.get(Title, saved_title_id)
            assert title is not None
            assert title.title == "Reopened title"
            assert title.rating == pytest.approx(7.5)
            assert len(title.source_links) == 1
            assert title.library_item is not None
            assert title.library_item.library_status is LibraryStatus.CURRENTLY_WATCHING
            assert title.library_item.is_favourite is True
            assert title.library_item.user_rating == pytest.approx(8.0)
            assert len(title.watch_progress) == 1
            assert title.watch_progress[0].position_seconds == pytest.approx(321.0)
            assert len(title.reading_progress) == 1
            assert title.reading_progress[0].page_number == 7
            assert len(title.bookmarks) == 1
            assert title.bookmarks[0].name == "Bookmark"
            setting = session.scalars(select(UserSetting).where(UserSetting.key == "reader.font_size")).one()
            assert setting.value == "18"
            assert isinstance(title.created_at, datetime)
    finally:
        second.close()


def test_delete_cascades_through_database_rules_only(database_file: Path) -> None:
    """Deleting a title through SQL removes child rows through ON DELETE CASCADE."""
    first = Database(database_file)
    first.initialize()
    with first.session_scope() as session:
        title = _make_title(session)
        session.add(LibraryItem(title=title, library_status=LibraryStatus.WATCHLIST))
        session.add(WatchProgress(title=title, episode_id="ep-1"))
        session.add(Bookmark(title=title, name="B"))
        title_id = title.id
    first.close()

    raw = sqlite3.connect(database_file)
    try:
        raw.execute("PRAGMA foreign_keys = ON")
        raw.execute("DELETE FROM titles WHERE id = ?", (title_id,))
        raw.commit()
        for table in ("library_items", "watch_progress", "bookmarks"):
            assert raw.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    finally:
        raw.close()
