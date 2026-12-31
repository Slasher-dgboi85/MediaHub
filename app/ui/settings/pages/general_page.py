"""General settings page: language, confirm on exit, startup and system tray.

Version 1.0-G adds the system tray controls.  Every value is saved through
the existing :class:`~app.core.config.ConfigManager` in the existing settings
file; no second settings store is used.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QWidget

from app.ui.settings.pages.base import SettingsPage

LANGUAGE_CHOICES: tuple[tuple[str, str], ...] = (("English", "en"),)
"""Available interface languages.  More languages are planned."""


class GeneralPage(SettingsPage):
    """General preferences that are supported by the current configuration."""

    section_id = "general"
    title = "General"

    def build_content(self) -> None:
        config = self.current_config

        language_label = QLabel("Application language", self)
        language_label.setObjectName("filterLabel")
        self.page_layout.addWidget(language_label)

        self.language_combo = QComboBox(self)
        self.language_combo.setObjectName("languageCombo")
        self.language_combo.setAccessibleName("Application language")
        for label, code in LANGUAGE_CHOICES:
            self.language_combo.addItem(label, code)
        if config.general.language not in [code for _, code in LANGUAGE_CHOICES]:
            self.language_combo.addItem(f"{config.general.language} (current)", config.general.language)
        self._select_language(config.general.language)
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        self.page_layout.addWidget(self.language_combo)

        self.language_note = QLabel("English is the only interface language in this version. More languages are planned.", self)
        self.language_note.setObjectName("emptyState")
        self.language_note.setWordWrap(True)
        self.page_layout.addWidget(self.language_note)

        self.confirm_on_exit_check = QCheckBox("Ask for confirmation before closing MediaHub", self)
        self.confirm_on_exit_check.setObjectName("confirmOnExitCheck")
        self.confirm_on_exit_check.setChecked(config.general.confirm_on_exit)
        self.confirm_on_exit_check.toggled.connect(self._on_confirm_changed)
        self.page_layout.addWidget(self.confirm_on_exit_check)

        startup_label = QLabel("Startup", self)
        startup_label.setObjectName("filterLabel")
        self.page_layout.addWidget(startup_label)

        self.restore_last_page_check = QCheckBox("Restore the last open page at startup", self)
        self.restore_last_page_check.setObjectName("restoreLastPageCheck")
        self.restore_last_page_check.setChecked(config.startup.restore_last_page)
        self.restore_last_page_check.toggled.connect(self._on_restore_changed)
        self.page_layout.addWidget(self.restore_last_page_check)

        self.launch_at_login_check = QCheckBox("Start MediaHub when I sign in (not available yet)", self)
        self.launch_at_login_check.setObjectName("launchAtLoginCheck")
        self.launch_at_login_check.setEnabled(False)
        self.launch_at_login_check.setToolTip("Starting with Windows is planned for a later version.")
        self.page_layout.addWidget(self.launch_at_login_check)

        self.start_minimized_check = QCheckBox("Start minimized to the system tray", self)
        self.start_minimized_check.setObjectName("startMinimizedCheck")
        self.start_minimized_check.setEnabled(self.tray_available)
        if self.tray_available:
            self.start_minimized_check.setToolTip("MediaHub starts hidden in the system tray.")
        else:
            self.start_minimized_check.setToolTip("The system tray is not available on this system.")
        self.start_minimized_check.setChecked(config.startup.start_minimized_to_tray)
        self.start_minimized_check.toggled.connect(self._on_start_minimized_changed)
        self.page_layout.addWidget(self.start_minimized_check)

        self.last_page_label = QLabel(f"Last saved page: {config.startup.last_page}", self)
        self.last_page_label.setObjectName("emptyState")
        self.page_layout.addWidget(self.last_page_label)

        # -- System tray (Version 1.0-G) ---------------------------------
        tray_label = QLabel("System tray and background behaviour", self)
        tray_label.setObjectName("filterLabel")
        self.page_layout.addWidget(tray_label)

        if self.tray_available:
            status_text = (
                "System tray: available. MediaHub can stay available in the tray while "
                "background tasks are active."
            )
        else:
            status_text = (
                "System tray: not available on this system. MediaHub keeps running as a "
                "normal desktop window and does not pretend to run in the tray."
            )
        self.tray_status_label = QLabel(status_text, self)
        self.tray_status_label.setObjectName("emptyState")
        self.tray_status_label.setWordWrap(True)
        self.page_layout.addWidget(self.tray_status_label)

        self.tray_enabled_check = QCheckBox("Enable system tray integration", self)
        self.tray_enabled_check.setObjectName("trayEnabledCheck")
        self.tray_enabled_check.setChecked(config.tray.enabled)
        self.tray_enabled_check.toggled.connect(self._on_tray_enabled_changed)
        self.page_layout.addWidget(self.tray_enabled_check)

        self.tray_minimize_check = QCheckBox(
            "Minimize to the system tray while background tasks are active", self
        )
        self.tray_minimize_check.setObjectName("trayMinimizeCheck")
        self.tray_minimize_check.setChecked(config.tray.minimize_to_tray)
        self.tray_minimize_check.toggled.connect(self._on_tray_minimize_changed)
        self.page_layout.addWidget(self.tray_minimize_check)

        self.tray_close_check = QCheckBox(
            "Close the window to the system tray while background tasks are active", self
        )
        self.tray_close_check.setObjectName("trayCloseCheck")
        self.tray_close_check.setChecked(config.tray.close_to_tray_when_active)
        self.tray_close_check.toggled.connect(self._on_tray_close_changed)
        self.page_layout.addWidget(self.tray_close_check)

        self.confirm_exit_with_tasks_check = QCheckBox(
            "Ask for confirmation before exiting with active background tasks", self
        )
        self.confirm_exit_with_tasks_check.setObjectName("confirmExitWithTasksCheck")
        self.confirm_exit_with_tasks_check.setChecked(config.tray.confirm_exit_with_active_tasks)
        self.confirm_exit_with_tasks_check.toggled.connect(self._on_confirm_exit_with_tasks_changed)
        self.page_layout.addWidget(self.confirm_exit_with_tasks_check)

        self.tray_notifications_check = QCheckBox("Show system tray notifications", self)
        self.tray_notifications_check.setObjectName("trayNotificationsCheck")
        self.tray_notifications_check.setChecked(config.tray.show_notifications)
        self.tray_notifications_check.toggled.connect(self._on_tray_notifications_changed)
        self.page_layout.addWidget(self.tray_notifications_check)

    # -- Reading and writing ----------------------------------------------

    def refresh(self) -> None:
        """Show the current values from the configuration."""
        config = self.current_config
        self._loading = True
        try:
            self._ensure_language_item(config.general.language)
            self._select_language(config.general.language)
            self.confirm_on_exit_check.setChecked(config.general.confirm_on_exit)
            self.restore_last_page_check.setChecked(config.startup.restore_last_page)
            self.start_minimized_check.setChecked(config.startup.start_minimized_to_tray)
            self.tray_enabled_check.setChecked(config.tray.enabled)
            self.tray_minimize_check.setChecked(config.tray.minimize_to_tray)
            self.tray_close_check.setChecked(config.tray.close_to_tray_when_active)
            self.confirm_exit_with_tasks_check.setChecked(config.tray.confirm_exit_with_active_tasks)
            self.tray_notifications_check.setChecked(config.tray.show_notifications)
        finally:
            self._loading = False
        self.last_page_label.setText(f"Last saved page: {config.startup.last_page}")

    def _ensure_language_item(self, code: str) -> None:
        """Add an item for a saved language value that is not in the fixed list."""
        if self.language_combo.findData(code) >= 0:
            return
        self._loading = True
        try:
            self.language_combo.addItem(f"{code} (current)", code)
        finally:
            self._loading = False

    def _select_language(self, code: str) -> None:
        index = self.language_combo.findData(code)
        if index >= 0:
            self.language_combo.setCurrentIndex(index)

    def _on_language_changed(self, index: int) -> None:
        if self._loading or index < 0:
            return
        code = self.language_combo.itemData(index)
        config = self.current_config
        if not isinstance(code, str) or code == config.general.language:
            return
        updated = replace(config, general=replace(config.general, language=code))
        self.save_config(updated)
        self.refresh()

    def _on_confirm_changed(self, checked: bool) -> None:
        if self._loading:
            return
        config = self.current_config
        if checked == config.general.confirm_on_exit:
            return
        updated = replace(config, general=replace(config.general, confirm_on_exit=checked))
        self.save_config(updated)
        self.refresh()

    def _on_restore_changed(self, checked: bool) -> None:
        if self._loading:
            return
        config = self.current_config
        if checked == config.startup.restore_last_page:
            return
        updated = replace(config, startup=replace(config.startup, restore_last_page=checked))
        self.save_config(updated)
        self.refresh()

    def _on_start_minimized_changed(self, checked: bool) -> None:
        if self._loading:
            return
        config = self.current_config
        if checked == config.startup.start_minimized_to_tray:
            return
        updated = replace(config, startup=replace(config.startup, start_minimized_to_tray=checked))
        self.save_config(updated)
        self.refresh()

    def _save_tray(self, **changes: bool) -> None:
        """Save one or more tray options through ConfigManager."""
        config = self.current_config
        updated = replace(config, tray=replace(config.tray, **changes))
        self.save_config(updated)
        self.refresh()

    def _on_tray_enabled_changed(self, checked: bool) -> None:
        if self._loading or checked == self.current_config.tray.enabled:
            return
        self._save_tray(enabled=checked)

    def _on_tray_minimize_changed(self, checked: bool) -> None:
        if self._loading or checked == self.current_config.tray.minimize_to_tray:
            return
        self._save_tray(minimize_to_tray=checked)

    def _on_tray_close_changed(self, checked: bool) -> None:
        if self._loading or checked == self.current_config.tray.close_to_tray_when_active:
            return
        self._save_tray(close_to_tray_when_active=checked)

    def _on_confirm_exit_with_tasks_changed(self, checked: bool) -> None:
        if self._loading or checked == self.current_config.tray.confirm_exit_with_active_tasks:
            return
        self._save_tray(confirm_exit_with_active_tasks=checked)

    def _on_tray_notifications_changed(self, checked: bool) -> None:
        if self._loading or checked == self.current_config.tray.show_notifications:
            return
        self._save_tray(show_notifications=checked)
