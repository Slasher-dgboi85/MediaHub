"""Live theme preview panel of the Theme Customizer.

The panel shows representative MediaHub interface parts: sidebar, navigation
items, header, card, buttons, primary and secondary text, an input field and
success, warning and error indicators.  The panel is restyled with
:func:`app.ui.theme_application.build_preview_stylesheet` from the unsaved
colours of the editing session.  The active application theme and the
application style sheet do not change.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.themes import REQUIRED_TOKENS
from app.ui.theme_application import apply_widget_stylesheet, build_preview_stylesheet

PREVIEW_NAV_ITEMS: tuple[str, ...] = ("Home", "Discover", "Anime", "Movie", "TV Series")
"""Navigation items shown in the preview sidebar.  The first one is selected."""


class ThemePreviewPanel(QWidget):
    """Live preview of a complete, unsaved theme."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("themePreviewPanel")
        self._colors: dict[str, str] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.preview_frame = QFrame(self)
        self.preview_frame.setObjectName("themePreview")
        self.preview_frame.setMinimumHeight(320)
        layout.addWidget(self.preview_frame)

        frame_layout = QHBoxLayout(self.preview_frame)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)

        # Sidebar with brand and navigation items.
        self.sidebar = QFrame(self.preview_frame)
        self.sidebar.setObjectName("previewSidebar")
        self.sidebar.setFixedWidth(124)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(8, 10, 8, 10)
        sidebar_layout.setSpacing(4)
        self.brand_label = QLabel("MediaHub", self.sidebar)
        self.brand_label.setObjectName("previewBrand")
        sidebar_layout.addWidget(self.brand_label)
        self.nav_buttons: list[QPushButton] = []
        for index, label in enumerate(PREVIEW_NAV_ITEMS):
            button = QPushButton(label, self.sidebar)
            button.setObjectName("previewNavActive" if index == 0 else "previewNav")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip("Preview only.")
            self.nav_buttons.append(button)
            sidebar_layout.addWidget(button)
        sidebar_layout.addStretch(1)
        frame_layout.addWidget(self.sidebar)

        # Main area: header, card, input and status indicators.
        main_area = QWidget(self.preview_frame)
        main_area.setObjectName("previewMain")
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.header = QFrame(main_area)
        self.header.setObjectName("previewHeader")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 8, 10, 8)
        header_layout.setSpacing(6)
        self.header_title = QLabel("Home", self.header)
        self.header_title.setObjectName("previewTitle")
        header_layout.addWidget(self.header_title)
        header_layout.addStretch(1)
        self.header_button = QPushButton("Settings", self.header)
        self.header_button.setObjectName("previewButton")
        self.header_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.header_button.setToolTip("Preview only.")
        header_layout.addWidget(self.header_button)
        main_layout.addWidget(self.header)

        body = QWidget(main_area)
        body.setObjectName("previewBody")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(10, 10, 10, 10)
        body_layout.setSpacing(8)

        self.card = QFrame(body)
        self.card.setObjectName("previewCard")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(6)
        self.card_title = QLabel("Continue watching", self.card)
        self.card_title.setObjectName("previewCardTitle")
        card_layout.addWidget(self.card_title)
        self.card_text = QLabel("Your recent items appear here.", self.card)
        self.card_text.setObjectName("previewSecondary")
        self.card_text.setWordWrap(True)
        card_layout.addWidget(self.card_text)
        card_buttons = QHBoxLayout()
        card_buttons.setSpacing(6)
        self.primary_button = QPushButton("Play", self.card)
        self.primary_button.setObjectName("previewPrimaryButton")
        self.primary_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.primary_button.setToolTip("Preview only.")
        card_buttons.addWidget(self.primary_button)
        self.secondary_button = QPushButton("Details", self.card)
        self.secondary_button.setObjectName("previewButton")
        self.secondary_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.secondary_button.setToolTip("Preview only.")
        card_buttons.addWidget(self.secondary_button)
        card_buttons.addStretch(1)
        card_layout.addLayout(card_buttons)
        body_layout.addWidget(self.card)

        self.search_input = QLineEdit(body)
        self.search_input.setObjectName("previewInput")
        self.search_input.setPlaceholderText("Search your library...")
        self.search_input.setReadOnly(True)
        self.search_input.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body_layout.addWidget(self.search_input)

        self.accent_label = QLabel("Accent link sample", body)
        self.accent_label.setObjectName("previewAccent")
        body_layout.addWidget(self.accent_label)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.success_label = QLabel("Success: Saved", body)
        self.success_label.setObjectName("previewSuccess")
        self.warning_label = QLabel("Warning: Low space", body)
        self.warning_label.setObjectName("previewWarning")
        self.error_label = QLabel("Error: Failed", body)
        self.error_label.setObjectName("previewError")
        status_row.addWidget(self.success_label)
        status_row.addWidget(self.warning_label)
        status_row.addWidget(self.error_label)
        status_row.addStretch(1)
        body_layout.addLayout(status_row)

        self.text_label = QLabel("Status: ready", body)
        self.text_label.setObjectName("previewText")
        body_layout.addWidget(self.text_label)
        body_layout.addStretch(1)

        main_layout.addWidget(body, 1)
        frame_layout.addWidget(main_area, 1)

    # -- Properties -------------------------------------------------------

    @property
    def colors(self) -> dict[str, str]:
        """The unsaved colours that the preview shows now."""
        return dict(self._colors)

    @property
    def stylesheet(self) -> str:
        """The preview style sheet of the unsaved colours."""
        return self.preview_frame.styleSheet()

    # -- Operations -------------------------------------------------------

    def set_theme(self, colors: Mapping[str, str]) -> None:
        """Show ``colors`` (all 14 semantic tokens) in the preview panel.

        Raises
        ------
        KeyError
            When a required semantic token is missing.
        """
        sheet = build_preview_stylesheet(colors)
        self._colors = {token.value: colors[token.value] for token in REQUIRED_TOKENS}
        apply_widget_stylesheet(self.preview_frame, sheet)


__all__ = ["PREVIEW_NAV_ITEMS", "ThemePreviewPanel"]
