"""Primary navigation sidebar with exactly seven navigation items.

The sidebar holds the MediaHub brand, the seven primary pages and the Settings
button near the bottom.  Settings is not a primary navigation item; it opens
the separate Settings window through ``MainWindow.open_settings()``.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.pages import (
    AnimePage,
    BasePage,
    DiscoverPage,
    HomePage,
    MangaPage,
    MoviePage,
    NovelsPage,
    TvSeriesPage,
)

SIDEBAR_WIDTH = 224


@dataclass(frozen=True)
class NavigationItem:
    """One primary navigation item: page identifier, exact label and page class."""

    page_id: str
    label: str
    page_class: type[BasePage]


PRIMARY_NAV_ITEMS: tuple[NavigationItem, ...] = (
    NavigationItem("home", "Home", HomePage),
    NavigationItem("discover", "Discover", DiscoverPage),
    NavigationItem("anime", "Anime", AnimePage),
    NavigationItem("movie", "Movie", MoviePage),
    NavigationItem("tv-series", "TV Series", TvSeriesPage),
    NavigationItem("manga", "Manga / Manhwa", MangaPage),
    NavigationItem("novels", "Novels", NovelsPage),
)
"""The exactly seven primary navigation items in display order."""

NAVIGATION_LABELS: tuple[str, ...] = tuple(item.label for item in PRIMARY_NAV_ITEMS)
"""Exact labels of the seven primary navigation items in display order."""

NAVIGATION_PAGE_IDS: tuple[str, ...] = tuple(item.page_id for item in PRIMARY_NAV_ITEMS)
"""Page identifiers of the seven primary navigation items in display order."""


class NavigationSidebar(QWidget):
    """Vertical list of the seven primary navigation buttons.

    Parameters
    ----------
    items:
        Navigation items to show.  Defaults to :data:`PRIMARY_NAV_ITEMS`.

    Signals
    -------
    navigation_changed(str)
        Emitted with the page identifier when the user selects another item.
    """

    navigation_changed = Signal(str)

    def __init__(
        self,
        items: tuple[NavigationItem, ...] = PRIMARY_NAV_ITEMS,
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not items:
            raise ValueError("The navigation sidebar needs at least one item.")
        self._items = tuple(items)
        self.setObjectName("navigation")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}

        for index, item in enumerate(self._items):
            button = QPushButton(item.label, self)
            button.setObjectName("navButton")
            button.setProperty("pageId", item.page_id)
            button.setCheckable(True)
            button.setAccessibleName(item.label)
            button.setToolTip(f"{item.label} (Alt+{index + 1})")
            button.setAutoDefault(False)
            self._group.addButton(button)
            self._buttons[item.page_id] = button
            layout.addWidget(button)
            button.clicked.connect(
                lambda checked=False, page_id=item.page_id: self._on_button_clicked(page_id, checked)
            )

    # -- Properties -------------------------------------------------------

    @property
    def items(self) -> tuple[NavigationItem, ...]:
        """The navigation items in display order."""
        return self._items

    @property
    def labels(self) -> tuple[str, ...]:
        """The exact button labels in display order."""
        return tuple(item.label for item in self._items)

    @property
    def page_ids(self) -> tuple[str, ...]:
        """The page identifiers in display order."""
        return tuple(item.page_id for item in self._items)

    @property
    def current_page_id(self) -> str | None:
        """Page identifier of the checked button, or ``None``."""
        for page_id, button in self._buttons.items():
            if button.isChecked():
                return page_id
        return None

    def button(self, page_id: str) -> QPushButton:
        """Return the button of one page.

        Raises
        ------
        KeyError
            When the page identifier is not part of this sidebar.
        """
        try:
            return self._buttons[page_id]
        except KeyError as exc:
            raise KeyError(f"Unknown navigation page '{page_id}'.") from exc

    def buttons(self) -> list[QPushButton]:
        """All navigation buttons in display order."""
        return [self._buttons[item.page_id] for item in self._items]

    # -- Operations -------------------------------------------------------

    def set_active(self, page_id: str) -> None:
        """Mark the button of ``page_id`` as the selected item.

        This does not emit :attr:`navigation_changed`; ``MainWindow`` calls it
        after it has already switched the page.
        """
        self.button(page_id).setChecked(True)

    def _on_button_clicked(self, page_id: str, checked: bool) -> None:
        if checked:
            self.navigation_changed.emit(page_id)


class Sidebar(QWidget):
    """Full sidebar: brand, primary navigation and Settings access at the bottom."""

    navigation_changed = Signal(str)
    settings_requested = Signal()

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(10)

        brand = QLabel("MediaHub", self)
        brand.setObjectName("brandTitle")
        subtitle = QLabel("Local media library", self)
        subtitle.setObjectName("brandSubtitle")
        layout.addWidget(brand)
        layout.addWidget(subtitle)
        layout.addSpacing(8)

        self.navigation = NavigationSidebar(parent=self)
        self.navigation.navigation_changed.connect(self.navigation_changed)
        layout.addWidget(self.navigation)
        layout.addStretch(1)

        self.settings_button = QPushButton("Settings", self)
        self.settings_button.setObjectName("sidebarSettingsButton")
        self.settings_button.setToolTip("Open settings (Ctrl+,)")
        self.settings_button.setAccessibleName("Settings")
        self.settings_button.clicked.connect(self.settings_requested)
        layout.addWidget(self.settings_button)

    @property
    def brand_title(self) -> str:
        """Text of the MediaHub brand label."""
        return self.findChild(QLabel, "brandTitle").text()  # type: ignore[union-attr]
