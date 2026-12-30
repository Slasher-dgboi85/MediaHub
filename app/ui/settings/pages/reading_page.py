"""Reading settings page: placeholder for the future manga and novel readers."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class ReadingPage(PlaceholderSettingsPage):
    """Planned reading preferences."""

    section_id = "reading"
    title = "Reading"
    description = (
        "Reading settings are planned for the manga and novel reader stages. "
        "The readers are not available in this version."
    )
    planned_options = (
        "Left-to-right page direction (planned)",
        "Right-to-left page direction (planned)",
        "Page fit mode (planned)",
        "Double-page mode (planned)",
        "Remember the reading position (planned)",
    )
