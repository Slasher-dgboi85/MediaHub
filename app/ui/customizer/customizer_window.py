"""Theme Customizer window of MediaHub (Version 1.0-F).

The window is a separate, non-modal dialog that is opened from
Settings -> Appearance -> Customize Theme.  It turns the theme customizer
backend of Version 1.0-D into an interactive graphical experience:

* theme selection and management (new, open, save, apply, rename, duplicate,
  delete, reset, import, export, cancel),
* an interactive colour wheel with HEX and RGB input,
* the monochromatic palette generator with selectable shades,
* the semantic colour editor for all 14 tokens,
* a live preview of the complete unsaved theme and
* WCAG accessibility and contrast information.

The window never creates a second theme system.  All editing goes through
:class:`~app.themes.customizer.ThemeCustomizer`; applying a theme goes through
:class:`~app.ui.theme_application.ThemeApplication`, which uses
:class:`~app.themes.manager.ThemeManager` and the existing settings file.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError, ThemeError
from app.core.paths import AppPaths
from app.themes import (
    DEFAULT_BASE_COLOR,
    ColorError,
    REQUIRED_TOKENS,
    Theme,
    ThemeCustomizer,
    ThemeExistsError,
    ThemeManager,
    ThemePreview,
    normalize_hex,
)
from app.ui.customizer.color_inputs import ColorInputs
from app.ui.customizer.color_wheel import ColorWheel
from app.ui.customizer.contrast_panel import ContrastPanel
from app.ui.customizer.palette_panel import PalettePanel
from app.ui.customizer.preview import ThemePreviewPanel
from app.ui.customizer.token_editor import TOKEN_LABELS, TokenEditor
from app.ui.settings.pages.base import repolish
from app.ui.theme_application import ThemeApplication

logger = logging.getLogger(__name__)

TEMPLATE_CHOICES: tuple[tuple[str, str | None], ...] = (
    ("Start from the default palette", None),
    ("Start from Light", "light"),
    ("Start from Dark", "dark"),
    ("Start from Pure Black", "pure-black"),
)
"""Templates for a new custom theme: label and template theme id or ``None``."""


class ThemeCustomizerWindow(QDialog):
    """Graphical Theme Customizer for MediaHub.

    Parameters
    ----------
    config_manager:
        The loaded :class:`ConfigManager`.  Kept for consistency with the
        Settings window; the customizer does not keep settings of its own.
    themes:
        The loaded :class:`ThemeManager`.
    theme_application:
        The :class:`ThemeApplication` that restyles the running application.
    paths:
        User and application paths.  Defaults to ``config_manager.paths``.
    customizer:
        Optional :class:`ThemeCustomizer` session.  Tests can pass one with a
        fixed clock or an in-memory store; by default a session is created
        for ``themes``.
    parent:
        Parent widget, normally the Settings window.

    Signals
    -------
    theme_applied(str)
        Emitted with the theme identifier after a theme was applied to the
        running application.
    """

    theme_applied = Signal(str)

    def __init__(
        self,
        config_manager: ConfigManager,
        themes: ThemeManager,
        theme_application: ThemeApplication,
        paths: AppPaths | None = None,
        *,
        customizer: ThemeCustomizer | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("themeCustomizer")
        self.setWindowTitle(f"{APP_NAME} - Theme Customizer")
        self.setModal(False)
        self.setMinimumSize(1020, 640)
        self.resize(1320, 840)
        self.config_manager = config_manager
        self.themes = themes
        self.theme_application = theme_application
        self.paths = paths if paths is not None else config_manager.paths
        self.customizer = customizer if customizer is not None else ThemeCustomizer(themes)
        self._picker_target: str | None = None
        self._syncing = False

        self._build_ui()
        self.start_from_active_theme()

    # -- UI construction --------------------------------------------------

    def _card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        """Create one titled card frame and return it with its layout."""
        card = QFrame(self)
        card.setObjectName("sectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        label = QLabel(title, card)
        label.setObjectName("sectionTitle")
        layout.addWidget(label)
        return card, layout

    def _column(self, *, minimum_width: int) -> tuple[QScrollArea, QVBoxLayout]:
        """Create one scrollable column of the customizer body."""
        scroll = QScrollArea(self)
        scroll.setObjectName("customizerColumn")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(minimum_width)
        content = QWidget(scroll)
        content.setObjectName("customizerColumnContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(10)
        scroll.setWidget(content)
        return scroll, layout

    def _build_ui(self) -> None:
        """Create all sections of the Theme Customizer."""
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("Theme Customizer", self)
        title.setObjectName("pageTitle")
        header.addWidget(title)
        self.status_label = QLabel("", self)
        self.status_label.setObjectName("customizerStatus")
        header.addWidget(self.status_label, 1)
        self.state_label = QLabel("", self)
        self.state_label.setObjectName("customizerStatus")
        self.state_label.setProperty("unsaved", "false")
        header.addWidget(self.state_label)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(12)

        left_scroll, left_layout = self._column(minimum_width=390)
        left_scroll.setMaximumWidth(460)
        left_layout.addWidget(self._build_theme_card())
        left_layout.addWidget(self._build_picker_card())
        palette_card, palette_layout = self._card("Monochromatic palette")
        self.palette_panel = PalettePanel(self.customizer, palette_card)
        self.palette_panel.status_message.connect(self._on_palette_message)
        self.palette_panel.theme_changed.connect(self._on_palette_theme_changed)
        palette_layout.addWidget(self.palette_panel)
        left_layout.addWidget(palette_card)
        left_layout.addStretch(1)
        body.addWidget(left_scroll)

        middle_scroll, middle_layout = self._column(minimum_width=390)
        token_card, token_layout = self._card("Semantic colours")
        token_note = QLabel(
            "Edit single colours here. Every change updates the live preview at once. "
            "Nothing changes your active theme until you apply or save the theme.",
            token_card,
        )
        token_note.setObjectName("emptyState")
        token_note.setWordWrap(True)
        token_layout.addWidget(token_note)
        self.token_editor = TokenEditor(token_card)
        self.token_editor.hex_committed.connect(self._on_token_hex_committed)
        self.token_editor.pick_requested.connect(self.select_token_for_picker)
        self.token_editor.reset_requested.connect(self._on_token_reset_requested)
        token_layout.addWidget(self.token_editor)
        middle_layout.addWidget(token_card)
        middle_layout.addStretch(1)
        body.addWidget(middle_scroll, 1)

        right_scroll, right_layout = self._column(minimum_width=370)
        preview_card, preview_layout = self._card("Live preview")
        self.preview_panel = ThemePreviewPanel(preview_card)
        preview_layout.addWidget(self.preview_panel)
        right_layout.addWidget(preview_card)
        contrast_card, contrast_layout = self._card("Accessibility and contrast")
        self.contrast_panel = ContrastPanel(contrast_card)
        contrast_layout.addWidget(self.contrast_panel)
        right_layout.addWidget(contrast_card)
        right_layout.addStretch(1)
        body.addWidget(right_scroll, 1)

        root.addLayout(body, 1)

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("settingsMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setProperty("error", "false")
        self.message_label.setProperty("success", "false")
        root.addWidget(self.message_label)

    def _build_theme_card(self) -> QFrame:
        """Create the theme selection and management card."""
        card, layout = self._card("Theme")

        new_row = QHBoxLayout()
        new_row.setSpacing(6)
        self.template_combo = QComboBox(card)
        self.template_combo.setObjectName("templateCombo")
        self.template_combo.setAccessibleName("Template for a new theme")
        self.template_combo.setToolTip(
            "Choose the starting point of a new custom theme. Built-in themes are copied, "
            "never changed."
        )
        for label, template_id in TEMPLATE_CHOICES:
            self.template_combo.addItem(label, template_id)
        new_row.addWidget(self.template_combo, 1)
        self.new_button = QPushButton("New Theme", card)
        self.new_button.setObjectName("newThemeButton")
        self.new_button.setToolTip("Create a new custom theme from the selected template.")
        self.new_button.clicked.connect(self.new_theme_from_template)
        new_row.addWidget(self.new_button)
        layout.addLayout(new_row)

        open_row = QHBoxLayout()
        open_row.setSpacing(6)
        self.theme_combo = QComboBox(card)
        self.theme_combo.setObjectName("themeCombo")
        self.theme_combo.setAccessibleName("Available themes")
        self.theme_combo.setToolTip(
            "Open a theme for editing. A built-in theme opens as a custom copy. "
            "Export and delete use this selection."
        )
        self.theme_combo.currentIndexChanged.connect(self._update_action_states)
        open_row.addWidget(self.theme_combo, 1)
        self.open_button = QPushButton("Open", card)
        self.open_button.setObjectName("openThemeButton")
        self.open_button.setToolTip("Open the selected theme for editing.")
        self.open_button.clicked.connect(self.open_selected_theme)
        open_row.addWidget(self.open_button)
        layout.addLayout(open_row)

        name_label = QLabel("Theme name", card)
        name_label.setObjectName("filterLabel")
        layout.addWidget(name_label)
        self.name_edit = QLineEdit(card)
        self.name_edit.setObjectName("themeNameEdit")
        self.name_edit.setMaxLength(80)
        self.name_edit.setAccessibleName("Theme name")
        self.name_edit.setToolTip("Display name of the custom theme.")
        self.name_edit.editingFinished.connect(self.apply_name_edit)
        layout.addWidget(self.name_edit)

        description_label = QLabel("Description (optional)", card)
        description_label.setObjectName("filterLabel")
        layout.addWidget(description_label)
        self.description_edit = QLineEdit(card)
        self.description_edit.setObjectName("themeDescriptionEdit")
        self.description_edit.setMaxLength(500)
        self.description_edit.setAccessibleName("Theme description")
        self.description_edit.editingFinished.connect(self.apply_description_edit)
        layout.addWidget(self.description_edit)

        self.id_label = QLabel("", card)
        self.id_label.setObjectName("emptyState")
        layout.addWidget(self.id_label)

        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        self.save_button = self._action_button(
            card,
            "Save Theme",
            "saveThemeButton",
            "Save the custom theme in the user theme folder.",
            self.save_current_theme,
        )
        self.apply_button = self._action_button(
            card,
            "Apply Theme",
            "applyThemeButton",
            "Save the theme, make it the active theme and restyle MediaHub at once.",
            self.apply_current_theme,
        )
        self.rename_button = self._action_button(
            card,
            "Rename",
            "renameThemeButton",
            "Apply the name in the field above. A saved theme is updated at once.",
            self.rename_current_theme,
        )
        self.duplicate_button = self._action_button(
            card,
            "Duplicate",
            "duplicateThemeButton",
            "Create a saved custom copy of the theme selected in the list above.",
            self.duplicate_current_theme,
        )
        self.delete_button = self._action_button(
            card,
            "Delete",
            "deleteThemeButton",
            "Delete the selected saved custom theme. Built-in themes are protected.",
            self.delete_selected_theme,
        )
        self.reset_button = self._action_button(
            card,
            "Reset Theme",
            "resetThemeButton",
            "Reset all colours and the name to the state in which you opened the theme.",
            self.reset_current_theme,
        )
        self.import_button = self._action_button(
            card,
            "Import JSON...",
            "importThemeButton",
            "Import a theme from a JSON file as a custom theme.",
            self._on_import_clicked,
        )
        self.export_button = self._action_button(
            card,
            "Export JSON...",
            "exportThemeButton",
            "Export the theme selected in the list above as a JSON file.",
            self._on_export_clicked,
        )
        self.cancel_button = self._action_button(
            card,
            "Cancel",
            "cancelCustomizerButton",
            "Discard the unsaved changes and close the Theme Customizer.",
            self.cancel_editing,
        )
        action_buttons = (
            self.save_button,
            self.apply_button,
            self.rename_button,
            self.duplicate_button,
            self.delete_button,
            self.reset_button,
            self.import_button,
            self.export_button,
            self.cancel_button,
        )
        for index, button in enumerate(action_buttons):
            actions.addWidget(button, index // 2, index % 2)
        actions.setColumnStretch(0, 1)
        actions.setColumnStretch(1, 1)
        layout.addLayout(actions)

        self.builtin_note = QLabel(
            "Light, Dark and Pure Black Mode are built-in themes. They can be opened as a "
            "copy, duplicated or exported, but they cannot be changed or deleted.",
            card,
        )
        self.builtin_note.setObjectName("emptyState")
        self.builtin_note.setWordWrap(True)
        layout.addWidget(self.builtin_note)
        return card

    def _action_button(
        self,
        parent: QWidget,
        text: str,
        object_name: str,
        tooltip: str,
        slot,
    ) -> QPushButton:
        """Create one theme action button."""
        button = QPushButton(text, parent)
        button.setObjectName(object_name)
        button.setToolTip(tooltip)
        button.clicked.connect(slot)
        return button

    def _build_picker_card(self) -> QFrame:
        """Create the colour wheel and base colour card."""
        card, layout = self._card("Colour wheel and base colour")

        target_label = QLabel("Colour to edit", card)
        target_label.setObjectName("filterLabel")
        layout.addWidget(target_label)
        self.target_combo = QComboBox(card)
        self.target_combo.setObjectName("pickerTargetCombo")
        self.target_combo.setAccessibleName("Colour to edit")
        self.target_combo.setToolTip(
            "Choose the base colour for palette generation or one semantic token. "
            "The wheel and the fields below edit this target."
        )
        self.target_combo.addItem("Base colour (palette generation)", "")
        for token in REQUIRED_TOKENS:
            self.target_combo.addItem(f"{TOKEN_LABELS[token]} ({token.value})", token.value)
        self.target_combo.currentIndexChanged.connect(self._on_picker_target_changed)
        layout.addWidget(self.target_combo)

        wheel_row = QHBoxLayout()
        wheel_row.setContentsMargins(0, 0, 0, 0)
        wheel_row.addStretch(1)
        self.wheel = ColorWheel(card)
        self.wheel.color_changed.connect(self._on_wheel_color_changed)
        wheel_row.addWidget(self.wheel)
        wheel_row.addStretch(1)
        layout.addLayout(wheel_row)

        self.color_inputs = ColorInputs(card)
        self.color_inputs.color_submitted.connect(self._on_color_inputs_submitted)
        self.color_inputs.validation_failed.connect(self._on_color_inputs_invalid)
        layout.addWidget(self.color_inputs)

        self.picker_note = QLabel("", card)
        self.picker_note.setObjectName("emptyState")
        self.picker_note.setWordWrap(True)
        layout.addWidget(self.picker_note)
        return card

    # -- Theme selection and session management ---------------------------

    def start_from_active_theme(self) -> Theme | None:
        """Open the active theme for editing.

        A custom theme is edited in place.  A built-in theme is opened as a
        new custom copy so that the built-in colours never change.
        """
        active_id = self.themes.active_theme_id
        try:
            theme = self.customizer.load_for_editing(active_id)
        except ThemeError as exc:
            try:
                theme = self.customizer.start_new_theme()
            except ThemeError as exc2:
                self.show_message(f"Could not open a theme for editing: {exc2}", error=True)
                return None
            self.show_message(
                f"Could not open the active theme: {exc}. A new theme is open.", error=True
            )
        else:
            if self.themes.is_builtin(active_id):
                self.show_message(
                    f"Built-in theme '{self.themes.get_theme(active_id).name}' is read-only. "
                    f"A custom copy is open for editing and is not saved yet.",
                    success=True,
                )
            else:
                self.show_message(f"Editing custom theme '{theme.name}'.", success=True)
        self._picker_target = None
        self._sync_session_into_editors()
        self._refresh_theme_choices(select=active_id)
        return theme

    def _sync_theme_fields(self) -> None:
        """Show the name, description and id of the editing session in the fields."""
        if not self.customizer.is_editing:
            self.name_edit.setText("")
            self.description_edit.setText("")
            self.id_label.setText("")
            return
        self.name_edit.setText(self.customizer.name)
        self.description_edit.setText(self.customizer.description)
        self.id_label.setText(f"Theme id: {self.customizer.theme_id}")

    def _sync_session_into_editors(self) -> None:
        """Refresh the palette panel, the colour picker and the preview."""
        self._sync_theme_fields()
        self.palette_panel.refresh_from_session()
        self._sync_picker_from_session()
        self._refresh_preview_and_editors()

    def _refresh_theme_choices(self, select: str | None = None) -> None:
        """Rebuild the theme list from ``ThemeManager``."""
        current = select if select is not None else self.theme_combo.currentData()
        self.theme_combo.blockSignals(True)
        try:
            self.theme_combo.clear()
            for theme in self.themes.list_themes():
                text = theme.name + (" (built-in)" if theme.built_in else "")
                self.theme_combo.addItem(text, theme.id)
            index = self.theme_combo.findData(current) if current else -1
            if index >= 0:
                self.theme_combo.setCurrentIndex(index)
        finally:
            self.theme_combo.blockSignals(False)
        self._update_action_states()

    def _update_action_states(self, *_args) -> None:
        """Enable or disable the theme actions for the current state."""
        editing = self.customizer.is_editing
        for button in (
            self.open_button,
            self.save_button,
            self.apply_button,
            self.rename_button,
            self.duplicate_button,
            self.reset_button,
            self.import_button,
            self.export_button,
            self.cancel_button,
        ):
            button.setEnabled(bool(editing))
        self.new_button.setEnabled(True)
        can_delete = False
        selected_id = self.theme_combo.currentData()
        if editing and isinstance(selected_id, str) and selected_id:
            try:
                selected = self.themes.get_theme(selected_id)
            except ThemeError:
                selected = None
            store = self.themes.theme_store
            can_delete = (
                selected is not None
                and not selected.built_in
                and not self.themes.is_builtin(selected_id)
                and store is not None
                and store.exists(selected_id)
            )
        self.delete_button.setEnabled(bool(can_delete))

    def _theme_exists(self, theme_id: str) -> bool:
        """Return ``True`` when ``theme_id`` is registered in the manager."""
        if not theme_id:
            return False
        try:
            self.themes.get_theme(theme_id)
        except ThemeError:
            return False
        return True

    def _current_is_saved(self) -> bool:
        """Return ``True`` when the editing session is a saved custom theme."""
        if not self.customizer.is_editing:
            return False
        theme_id = self.customizer.theme_id
        return self._theme_exists(theme_id) and not self.themes.is_builtin(theme_id)

    # -- Colour picker ----------------------------------------------------

    def _sync_picker_from_session(self) -> None:
        """Show the colour of the current picker target in the wheel and fields."""
        self._syncing = True
        try:
            editing = self.customizer.is_editing
            self.target_combo.blockSignals(True)
            try:
                if self._picker_target is None:
                    self.target_combo.setCurrentIndex(0)
                    value = (self.customizer.base_color if editing else None) or DEFAULT_BASE_COLOR
                else:
                    index = self.target_combo.findData(self._picker_target)
                    if index < 0:
                        self._picker_target = None
                        self.target_combo.setCurrentIndex(0)
                        value = (self.customizer.base_color if editing else None) or DEFAULT_BASE_COLOR
                    else:
                        self.target_combo.setCurrentIndex(index)
                        value = (
                            self.customizer.get_token(self._picker_target)
                            if editing
                            else DEFAULT_BASE_COLOR
                        )
            finally:
                self.target_combo.blockSignals(False)
            self._set_picker_color(value)
        finally:
            self._syncing = False
        self._update_picker_note()

    def _set_picker_color(self, value: str) -> None:
        """Show ``value`` in the colour wheel and the HEX/RGB fields."""
        self.wheel.set_color(value)
        self.color_inputs.set_color(value)

    def _update_picker_note(self) -> None:
        """Explain what the colour wheel edits now."""
        if self._picker_target is None:
            self.picker_note.setText(
                "Editing the base colour. Select Generate Palette to build monochromatic "
                "shades from it, or choose a token above to edit one semantic colour directly."
            )
        else:
            label = TOKEN_LABELS.get(self._picker_target, self._picker_target)  # type: ignore[arg-type]
            self.picker_note.setText(
                f"Editing token '{self._picker_target}' ({label}). Each change is applied to "
                "the unsaved theme preview at once."
            )

    def _on_picker_target_changed(self, index: int) -> None:
        """Load the selected target colour into the wheel and fields."""
        if self._syncing:
            return
        data = self.target_combo.itemData(index)
        self._picker_target = data if isinstance(data, str) and data else None
        if not self.customizer.is_editing:
            self._update_picker_note()
            return
        if self._picker_target is None:
            value = self.customizer.base_color or DEFAULT_BASE_COLOR
        else:
            value = self.customizer.get_token(self._picker_target)
        self._syncing = True
        try:
            self._set_picker_color(value)
        finally:
            self._syncing = False
        self._update_picker_note()

    def select_token_for_picker(self, token: str) -> None:
        """Select one semantic token in the colour wheel target list."""
        index = self.target_combo.findData(token)
        if index < 0:
            self.show_message(f"Unknown colour token '{token}'.", error=True)
            return
        if self.target_combo.currentIndex() == index:
            self._on_picker_target_changed(index)
        else:
            self.target_combo.setCurrentIndex(index)

    def _on_wheel_color_changed(self, hex_value: str) -> None:
        """Apply a colour chosen on the colour wheel."""
        self._on_picker_color_selected(hex_value)

    def _on_color_inputs_submitted(self, hex_value: str) -> None:
        """Apply a colour entered in the HEX or RGB fields."""
        self._on_picker_color_selected(hex_value)

    def _on_color_inputs_invalid(self, message: str) -> None:
        """Show a validation message from the HEX/RGB fields."""
        self.show_message(message, error=True)

    def _on_picker_color_selected(self, hex_value: str) -> None:
        """Use a colour from the wheel or the fields for the current target."""
        if self._syncing or not self.customizer.is_editing:
            return
        try:
            normalized = normalize_hex(hex_value)
        except ColorError:
            self.show_message(f"'{hex_value}' is not a valid HEX colour.", error=True)
            return
        self._syncing = True
        try:
            self.wheel.set_color(normalized)
            self.color_inputs.set_color(normalized)
        finally:
            self._syncing = False
        try:
            if self._picker_target is None:
                self.customizer.set_base_color(normalized)
                self.show_message(
                    f"Base colour set to {normalized}. Select Generate Palette to build shades.",
                    success=True,
                )
            else:
                token = self._picker_target
                self.customizer.set_token(token, normalized)
                self.show_message(f"{token} set to {normalized}.", success=True)
        except ThemeError as exc:
            self.show_message(f"Could not use that colour: {exc}", error=True)
            return
        if self._picker_target is not None:
            self._refresh_preview_and_editors()

    # -- Preview, tokens and contrast refresh -----------------------------

    def _refresh_preview_and_editors(self) -> None:
        """Show the current unsaved colours in the editor, preview and contrast panel."""
        if not self.customizer.is_editing:
            return
        try:
            preview = self.customizer.get_preview_data()
        except ThemeError as exc:
            self.show_message(f"Could not read the theme preview: {exc}", error=True)
            return
        colors = preview.colors
        border = colors["border"]
        highlight = colors["primary"]
        self.token_editor.set_colors(colors, border_hex=border, highlight_hex=highlight)
        self.preview_panel.set_theme(colors)
        self.contrast_panel.set_report(preview.contrast)
        self.palette_panel.set_theme_colors(colors)
        self.color_inputs.set_swatch_colors(border_hex=border, highlight_hex=highlight)
        self._update_state_labels(preview)
        self._update_action_states()

    def _update_state_labels(self, preview: ThemePreview) -> None:
        """Show the theme name, the id and the unsaved state."""
        self.status_label.setText(f"Theme: {preview.name} ({preview.theme_id})")
        if preview.has_unsaved_changes:
            self.state_label.setText("Unsaved changes")
            self.state_label.setProperty("unsaved", "true")
        else:
            self.state_label.setText("Saved")
            self.state_label.setProperty("unsaved", "false")
        repolish(self.state_label)
        self.id_label.setText(f"Theme id: {preview.theme_id}")

    # -- Name and description ---------------------------------------------

    def apply_name_edit(self) -> bool:
        """Apply the text of the theme name field to the editing session."""
        if not self.customizer.is_editing:
            return False
        try:
            name = self.customizer.set_name(self.name_edit.text())
        except ThemeError as exc:
            self.show_message(f"Invalid theme name: {exc}", error=True)
            self.name_edit.setText(self.customizer.name)
            return False
        self.name_edit.setText(name)
        self._refresh_preview_and_editors()
        return True

    def apply_description_edit(self) -> bool:
        """Apply the text of the description field to the editing session."""
        if not self.customizer.is_editing:
            return False
        try:
            description = self.customizer.set_description(self.description_edit.text())
        except ThemeError as exc:
            self.show_message(f"Invalid theme description: {exc}", error=True)
            self.description_edit.setText(self.customizer.description)
            return False
        self.description_edit.setText(description)
        self._refresh_preview_and_editors()
        return True

    # -- Theme actions ----------------------------------------------------

    def _confirm(self, title: str, text: str) -> bool:
        """Ask the user a yes/no question.  Returns ``True`` for Yes."""
        answer = QMessageBox.question(
            self,
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def new_theme_from_template(self) -> Theme | None:
        """Create a new, unsaved custom theme from the selected template."""
        if (
            self.customizer.is_editing
            and self.customizer.has_unsaved_changes
            and not self._confirm(
                "New theme",
                "Discard the unsaved changes in the current theme and start a new theme?",
            )
        ):
            return None
        template = self.template_combo.currentData()
        try:
            if template is None:
                theme = self.customizer.start_new_theme()
            else:
                theme = self.customizer.start_new_theme(template=str(template))
        except ThemeError as exc:
            self.show_message(f"Could not create a new theme: {exc}", error=True)
            return None
        self._picker_target = None
        self._sync_session_into_editors()
        if template is None:
            source_text = "using the default palette"
        else:
            source_text = f"from {self.themes.get_theme(str(template)).name}"
        self.show_message(
            f"New theme '{theme.name}' created {source_text}. "
            "Change colours and select Save Theme to keep it.",
            success=True,
        )
        return theme

    def open_selected_theme(self) -> Theme | None:
        """Open the theme selected in the theme list."""
        theme_id = self.theme_combo.currentData()
        if not isinstance(theme_id, str) or not theme_id:
            self.show_message("Choose a theme to open.", error=True)
            return None
        return self.open_theme(theme_id)

    def open_theme(self, theme_id: str) -> Theme | None:
        """Open ``theme_id`` for editing.

        Built-in themes open as a new custom copy.  Unsaved changes in the
        current session are discarded only after a confirmation.
        """
        if (
            self.customizer.is_editing
            and self.customizer.has_unsaved_changes
            and not self._confirm(
                "Open theme",
                "Discard the unsaved changes in the current theme and open another theme?",
            )
        ):
            return None
        try:
            theme = self.customizer.load_for_editing(theme_id)
        except ThemeError as exc:
            self.show_message(f"Could not open the theme: {exc}", error=True)
            return None
        self._picker_target = None
        self._sync_session_into_editors()
        self._refresh_theme_choices(select=theme_id)
        if self.themes.is_builtin(theme_id):
            self.show_message(
                f"Built-in theme '{self.themes.get_theme(theme_id).name}' is read-only. "
                "A custom copy is open for editing and is not saved yet.",
                success=True,
            )
        else:
            self.show_message(f"Editing custom theme '{theme.name}'.", success=True)
        return theme

    def save_current_theme(self) -> Theme | None:
        """Save the editing session through :class:`ThemeCustomizer`."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return None
        try:
            self.customizer.set_name(self.name_edit.text())
            self.customizer.set_description(self.description_edit.text())
        except ThemeError as exc:
            self.show_message(f"Could not save the theme: {exc}", error=True)
            return None
        try:
            theme = self.customizer.save_theme()
        except ThemeError as exc:
            self.show_message(f"Could not save the theme: {exc}", error=True)
            return None
        self.name_edit.setText(theme.name)
        self.description_edit.setText(theme.description)
        self._refresh_theme_choices(select=theme.id)
        self._refresh_preview_and_editors()
        if theme.id == self.themes.active_theme_id:
            self.theme_application.refresh()
        self.show_message(f"Theme saved: {theme.name} ({theme.id}).", success=True)
        return theme

    def apply_current_theme(self) -> Theme | None:
        """Save the theme when needed and make it the active application theme."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return None
        try:
            self.customizer.set_name(self.name_edit.text())
            self.customizer.set_description(self.description_edit.text())
        except ThemeError as exc:
            self.show_message(f"Could not apply the theme: {exc}", error=True)
            return None
        theme_id = self.customizer.theme_id
        if self.customizer.has_unsaved_changes or not self._theme_exists(theme_id):
            saved = self.save_current_theme()
            if saved is None:
                return None
            theme_id = saved.id
        try:
            theme = self.theme_application.set_theme(theme_id)
        except (ThemeError, ConfigurationError) as exc:
            self.show_message(f"Could not apply the theme: {exc}", error=True)
            return None
        self.theme_applied.emit(theme.id)
        self._refresh_preview_and_editors()
        self.show_message(f"Theme applied: {theme.name} ({theme.id}).", success=True)
        return theme

    def rename_current_theme(self) -> bool:
        """Apply the name field; saved custom themes are updated at once."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return False
        new_name = self.name_edit.text().strip()
        try:
            applied = self.customizer.set_name(new_name)
        except ThemeError as exc:
            self.show_message(f"Could not rename the theme: {exc}", error=True)
            return False
        if self._current_is_saved():
            try:
                theme = self.customizer.save_theme()
            except ThemeError as exc:
                self.show_message(f"Could not rename the theme: {exc}", error=True)
                return False
            self.name_edit.setText(theme.name)
            self._refresh_theme_choices(select=theme.id)
            self._refresh_preview_and_editors()
            if theme.id == self.themes.active_theme_id:
                self.theme_application.refresh()
            self.show_message(f"Theme renamed to {theme.name}.", success=True)
        else:
            self.name_edit.setText(applied)
            self._refresh_preview_and_editors()
            self.show_message(
                f"Theme name changed to {applied}. Save the theme to keep it.", success=True
            )
        return True

    def duplicate_current_theme(self) -> Theme | None:
        """Create a saved custom copy of the selected theme and open the copy."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return None
        if self.customizer.has_unsaved_changes and not self._confirm(
            "Duplicate theme",
            "Discard the unsaved changes in the current theme and open the duplicate?",
        ):
            return None
        source_id = self.theme_combo.currentData()
        if not isinstance(source_id, str) or not source_id:
            source_id = self.customizer.theme_id
        try:
            copy_theme = self.customizer.duplicate_theme(source_id)
        except ThemeError as exc:
            self.show_message(f"Could not duplicate the theme: {exc}", error=True)
            return None
        try:
            opened = self.customizer.load_for_editing(copy_theme.id)
        except ThemeError as exc:
            self.show_message(
                f"Theme duplicated as '{copy_theme.name}', but it could not be opened: {exc}",
                error=True,
            )
            opened = copy_theme
        self._picker_target = None
        self._sync_session_into_editors()
        self._refresh_theme_choices(select=copy_theme.id)
        self.show_message(
            f"Duplicated theme as '{copy_theme.name}' ({copy_theme.id}).", success=True
        )
        return opened

    def delete_selected_theme(self) -> bool:
        """Delete the selected saved custom theme after a confirmation."""
        theme_id = self.theme_combo.currentData()
        if not isinstance(theme_id, str) or not theme_id:
            self.show_message("Choose a custom theme to delete.", error=True)
            return False
        try:
            theme = self.themes.get_theme(theme_id)
        except ThemeError:
            self.show_message("Only saved custom themes can be deleted.", error=True)
            return False
        if theme.built_in or self.themes.is_builtin(theme_id):
            self.show_message(
                f"'{theme.name}' is a built-in theme and cannot be deleted.", error=True
            )
            return False
        if not self._confirm(
            "Delete theme",
            f"Delete the custom theme '{theme.name}' ({theme.id})? This cannot be undone.",
        ):
            return False
        previous_active = self.themes.active_theme_id
        try:
            self.customizer.delete_theme(theme.id)
        except ThemeError as exc:
            self.show_message(f"Could not delete the theme: {exc}", error=True)
            return False
        if self.themes.active_theme_id != previous_active:
            try:
                self.theme_application.set_theme(self.themes.active_theme_id)
            except (ThemeError, ConfigurationError):
                self.theme_application.refresh()
        self._refresh_theme_choices()
        self._refresh_preview_and_editors()
        self.show_message(f"Theme deleted: {theme.name}.", success=True)
        return True

    def reset_current_theme(self) -> bool:
        """Reset the whole editing session to the state it started in."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return False
        if (
            self.customizer.has_unsaved_changes
            and not self._confirm(
                "Reset theme",
                "Discard all unsaved changes and reset the theme to the colours and name "
                "in which you opened it?",
            )
        ):
            return False
        try:
            self.customizer.reset_theme()
        except ThemeError as exc:
            self.show_message(f"Could not reset the theme: {exc}", error=True)
            return False
        self._picker_target = None
        self._sync_session_into_editors()
        self.show_message("Theme reset to its starting colours and name.", success=True)
        return True

    def reset_token(self, token: str) -> bool:
        """Reset one semantic token to the template colour."""
        if not self.customizer.is_editing:
            self.show_message("No theme is open for editing.", error=True)
            return False
        try:
            value = self.customizer.reset_token(token)
        except ThemeError as exc:
            self.show_message(f"Could not reset {token}: {exc}", error=True)
            return False
        self._refresh_preview_and_editors()
        if self._picker_target == token:
            self._sync_picker_from_session()
        self.show_message(f"{token} reset to {value}.", success=True)
        return True

    # -- Token editor signals ---------------------------------------------

    def _on_token_hex_committed(self, token: str, text: str) -> None:
        """Validate and apply one HEX value from the token editor."""
        if not self.customizer.is_editing:
            return
        try:
            normalized = normalize_hex(text)
        except ColorError:
            self.show_message(
                f"Invalid HEX colour for {token}: '{text}'. Use #RRGGBB, in upper or lower case.",
                error=True,
            )
            self._refresh_preview_and_editors()
            return
        try:
            self.customizer.set_token(token, normalized)
        except ThemeError as exc:
            self.show_message(f"Could not set {token}: {exc}", error=True)
            self._refresh_preview_and_editors()
            return
        self._refresh_preview_and_editors()
        if self._picker_target == token:
            self._sync_picker_from_session()
        self.show_message(f"{token} set to {normalized}.", success=True)

    def _on_token_reset_requested(self, token: str) -> None:
        """Reset one token after its reset button was pressed."""
        self.reset_token(token)

    # -- Palette signals --------------------------------------------------

    def _on_palette_message(self, text: str, error: bool) -> None:
        """Show a message from the palette panel."""
        self.show_message(text, error=error, success=not error)

    def _on_palette_theme_changed(self) -> None:
        """Refresh the preview after a palette changed the theme colours."""
        self._refresh_preview_and_editors()
        if self._picker_target is not None:
            self._sync_picker_from_session()

    # -- Import and export ------------------------------------------------

    def import_theme_file(self, path: Path | str) -> Theme | None:
        """Import a theme JSON file as a custom theme and open it for editing."""
        try:
            theme = self.customizer.import_theme(path)
        except ThemeError as exc:
            message = f"Could not import the theme: {exc}"
            if isinstance(exc, ThemeExistsError):
                if not self._confirm(
                    "Replace theme",
                    f"{exc}\n\nDo you want to replace the existing custom theme?",
                ):
                    return None
                try:
                    theme = self.customizer.import_theme(path, overwrite=True)
                except ThemeError as second:
                    self.show_message(f"Could not import the theme: {second}", error=True)
                    return None
            else:
                self.show_message(message, error=True)
                return None
        self._refresh_theme_choices(select=theme.id)
        try:
            opened = self.customizer.load_for_editing(theme.id)
        except ThemeError as exc:
            self.show_message(
                f"Theme imported as '{theme.name}', but it could not be opened: {exc}",
                error=True,
            )
            opened = theme
        self._picker_target = None
        self._sync_session_into_editors()
        self._refresh_theme_choices(select=theme.id)
        self.show_message(f"Theme imported: {theme.name} ({theme.id}).", success=True)
        return opened

    def export_theme_file(self, destination: Path | str) -> Path | None:
        """Export the theme selected in the theme list as a JSON file."""
        target_id = self.theme_combo.currentData()
        if not isinstance(target_id, str) or not target_id:
            if self.customizer.is_editing:
                target_id = self.customizer.theme_id
            else:
                self.show_message("No theme is available to export.", error=True)
                return None
        if (
            self.customizer.is_editing
            and target_id == self.customizer.theme_id
            and self.customizer.has_unsaved_changes
        ):
            self.show_message("Save the theme before you export it.", error=True)
            return None
        try:
            written = self.customizer.export_theme(target_id, destination)
        except ThemeError as exc:
            if isinstance(exc, ThemeExistsError):
                if not self._confirm(
                    "Replace export file",
                    f"The file {Path(destination).name} already exists. Replace it?",
                ):
                    return None
                try:
                    written = self.customizer.export_theme(target_id, destination, overwrite=True)
                except ThemeError as second:
                    self.show_message(f"Could not export the theme: {second}", error=True)
                    return None
            else:
                self.show_message(f"Could not export the theme: {exc}", error=True)
                return None
        self.show_message(f"Theme exported to {written}.", success=True)
        return written

    def _suggested_export_name(self) -> str:
        """Return a useful default file name for the export dialog."""
        target_id = self.theme_combo.currentData()
        if isinstance(target_id, str) and target_id:
            return f"{target_id}.json"
        return "theme.json"

    def _on_import_clicked(self) -> None:
        """Ask for a theme JSON file and import it."""
        path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Import theme JSON",
            "",
            "Theme files (*.json);;All files (*)",
        )
        if path:
            self.import_theme_file(path)

    def _on_export_clicked(self) -> None:
        """Ask for a destination file and export the selected theme."""
        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export theme JSON",
            self._suggested_export_name(),
            "Theme files (*.json);;All files (*)",
        )
        if path:
            self.export_theme_file(path)

    # -- Closing and messages ---------------------------------------------

    def cancel_editing(self) -> bool:
        """Cancel editing, discard unsaved changes after a confirmation and close."""
        if self.customizer.is_editing and self.customizer.has_unsaved_changes:
            if not self._confirm(
                "Cancel editing",
                "Discard the unsaved theme changes and close the Theme Customizer?",
            ):
                return False
        self.customizer.cancel_editing()
        super().reject()
        return True

    def reject(self) -> None:  # noqa: D401 - Qt method name
        """Handle Esc: same as Cancel editing."""
        self.cancel_editing()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        """Ask before closing with unsaved changes."""
        if self.customizer.is_editing:
            if self.customizer.has_unsaved_changes and not self._confirm(
                "Close Theme Customizer",
                "Discard the unsaved theme changes and close the Theme Customizer?",
            ):
                event.ignore()
                return
            self.customizer.cancel_editing()
        super().closeEvent(event)

    def show_message(self, text: str, *, error: bool = False, success: bool = False) -> None:
        """Show a message below the customizer content."""
        self.message_label.setText(text)
        self.message_label.setProperty("error", "true" if error else "false")
        self.message_label.setProperty("success", "true" if success and not error else "false")
        repolish(self.message_label)


__all__ = ["TEMPLATE_CHOICES", "ThemeCustomizerWindow"]
