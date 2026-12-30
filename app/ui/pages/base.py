"""Shared building blocks for the seven primary pages.

The widgets in this module only choose structure (cards, chips, empty states,
banners).  They never set colours: the style sheet from
:mod:`app.ui.theme_application` styles them by object name and by the
``checked`` / ``enabled`` widget states.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class PageHeader(QWidget):
    """Title and short description at the top of a page."""

    def __init__(self, title: str, subtitle: str = "", *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("pageTitle")
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        if subtitle:
            self.subtitle_label = QLabel(subtitle, self)
            self.subtitle_label.setObjectName("pageSubtitle")
            self.subtitle_label.setWordWrap(True)
            layout.addWidget(self.subtitle_label)

    @property
    def title(self) -> str:
        """The page title text."""
        return self.title_label.text()

    @property
    def subtitle(self) -> str:
        """The page subtitle text, or an empty string."""
        label = getattr(self, "subtitle_label", None)
        return label.text() if label is not None else ""


class NoticeBanner(QLabel):
    """A readable information banner for planned features and notices."""

    def __init__(self, text: str, *, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("noticeBanner")
        self.setWordWrap(True)


class SectionCard(QFrame):
    """A card with a heading and an empty-state text.

    In Version 1.0-E the cards show meaningful empty states.  Later stages
    replace the empty label with real content.
    """

    def __init__(self, title: str, empty_text: str, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionCard")
        self._title = title
        self._empty_text = empty_text
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("sectionTitle")
        self.title_label.setWordWrap(True)
        self.empty_label = QLabel(empty_text, self)
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.empty_label)

    @property
    def title(self) -> str:
        """Heading of the card."""
        return self._title

    @property
    def empty_text(self) -> str:
        """Text shown while the section has no content."""
        return self._empty_text

    def set_empty_text(self, text: str) -> None:
        """Replace the empty-state text."""
        self._empty_text = text
        self.empty_label.setText(text)


class SearchEntry(QWidget):
    """A search entry point that is clearly marked as not connected yet."""

    def __init__(self, placeholder: str, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.field = QLineEdit(self)
        self.field.setObjectName("searchField")
        self.field.setPlaceholderText(placeholder)
        self.field.setAccessibleName("Search")
        self.field.setEnabled(False)
        self.field.setToolTip("Search is available in a later version.")
        self.button = QPushButton("Search", self)
        self.button.setObjectName("searchButton")
        self.button.setEnabled(False)
        self.button.setToolTip("Search is available in a later version.")
        row.addWidget(self.field, 1)
        row.addWidget(self.button)
        layout.addLayout(row)
        self.note = QLabel("Search is not connected yet. It arrives in a later version.", self)
        self.note.setObjectName("emptyState")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)


class ChipBar(QWidget):
    """A row of checkable section chips.  Exactly one chip is selected."""

    selection_changed = Signal(str)

    COLUMNS = 4

    def __init__(self, labels: Sequence[str], *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if not labels:
            raise ValueError("A ChipBar needs at least one label.")
        self._labels = tuple(labels)
        self._buttons: dict[str, QPushButton] = {}
        self._current = self._labels[0]
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        for index, label in enumerate(self._labels):
            button = QPushButton(label, self)
            button.setObjectName("chipButton")
            button.setCheckable(True)
            button.setAccessibleName(label)
            button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self._group.addButton(button)
            self._buttons[label] = button
            grid.addWidget(button, index // self.COLUMNS, index % self.COLUMNS, Qt.AlignmentFlag.AlignLeft)
            button.clicked.connect(lambda checked=False, value=label: self._on_clicked(value, checked))
        for column in range(self.COLUMNS):
            grid.setColumnStretch(column, 1)
        self._buttons[self._current].setChecked(True)

    # -- Properties -------------------------------------------------------

    @property
    def labels(self) -> tuple[str, ...]:
        """All chip labels in display order."""
        return self._labels

    @property
    def current_label(self) -> str:
        """The label of the selected chip."""
        return self._current

    def button(self, label: str) -> QPushButton:
        """Return the button of one chip."""
        try:
            return self._buttons[label]
        except KeyError as exc:
            raise KeyError(f"Unknown chip '{label}'.") from exc

    def buttons(self) -> list[QPushButton]:
        """All chip buttons in display order."""
        return [self._buttons[label] for label in self._labels]

    # -- Operations -------------------------------------------------------

    def select(self, label: str) -> None:
        """Select one chip and emit :attr:`selection_changed` when it changes."""
        button = self.button(label)
        if label == self._current and button.isChecked():
            return
        button.setChecked(True)
        self._current = label
        self.selection_changed.emit(label)

    def _on_clicked(self, label: str, checked: bool) -> None:
        if not checked or label == self._current:
            return
        self._current = label
        self.selection_changed.emit(label)


class GenrePlaceholder(QWidget):
    """Genre filter area with disabled chips for a later metadata stage."""

    GENRES: tuple[str, ...] = (
        "Action",
        "Adventure",
        "Comedy",
        "Drama",
        "Fantasy",
        "Horror",
        "Mystery",
        "Romance",
        "Sci-Fi",
        "Slice of Life",
        "Thriller",
        "Sports",
    )

    COLUMNS = 4

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        label = QLabel("Genres", self)
        label.setObjectName("filterLabel")
        layout.addWidget(label)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.genre_buttons: dict[str, QPushButton] = {}
        for index, genre in enumerate(self.GENRES):
            button = QPushButton(genre, self)
            button.setObjectName("chipButton")
            button.setCheckable(True)
            button.setEnabled(False)
            button.setAccessibleName(f"Genre: {genre}")
            button.setToolTip("Genre filtering is available in a later version.")
            button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self.genre_buttons[genre] = button
            grid.addWidget(button, index // self.COLUMNS, index % self.COLUMNS, Qt.AlignmentFlag.AlignLeft)
        for column in range(self.COLUMNS):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)
        note = QLabel("Genre filtering arrives with the metadata stage. These chips are placeholders.", self)
        note.setObjectName("emptyState")
        note.setWordWrap(True)
        layout.addWidget(note)


class ResultsArea(QFrame):
    """Content results area with a meaningful empty state."""

    def __init__(self, title: str, empty_text: str, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("resultsArea")
        self._empty_text = empty_text
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("sectionTitle")
        self.empty_label = QLabel(empty_text, self)
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.empty_label)

    @property
    def empty_text(self) -> str:
        """The current empty-state text."""
        return self._empty_text

    def set_empty_text(self, text: str) -> None:
        """Replace the empty-state text."""
        self._empty_text = text
        self.empty_label.setText(text)


class BasePage(QWidget):
    """Base class of the seven primary pages.

    The page has a vertical scroll area with a title, a subtitle and the
    content built by :meth:`build_content`.  The content scrolls when the
    window is small and stretches when the window grows.
    """

    page_id: str = ""
    title: str = ""
    subtitle: str = ""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("pageScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.content = QWidget()
        self.content.setObjectName("pageContent")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(24, 20, 24, 24)
        self.content_layout.setSpacing(16)
        self.scroll_area.setWidget(self.content)
        outer.addWidget(self.scroll_area)

        self.header = PageHeader(self.title, self.subtitle, parent=self.content)
        self.content_layout.addWidget(self.header)

        self.build_content()
        self.content_layout.addStretch(1)

    def build_content(self) -> None:
        """Create the page-specific widgets.  Subclasses override this."""

    def add_notice(self, text: str) -> NoticeBanner:
        """Add an information banner to the page and return it."""
        banner = NoticeBanner(text, parent=self.content)
        self.content_layout.addWidget(banner)
        return banner
