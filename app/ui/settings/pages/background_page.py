"""Background settings page: placeholder for background services and the tray."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class BackgroundPage(PlaceholderSettingsPage):
    """Planned background and system tray preferences."""

    section_id = "background"
    title = "Background"
    description = (
        "Background services and the system tray are planned for later versions. "
        "MediaHub does not run in the system tray in this version."
    )
    planned_options = (
        "Enable the system tray icon (planned)",
        "Minimize to the system tray (planned)",
        "Close to the system tray while tasks are active (planned)",
        "Show notifications (planned)",
    )
