"""Library settings page: placeholder for future library preferences."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class LibraryPage(PlaceholderSettingsPage):
    """Planned library preferences."""

    section_id = "library"
    title = "Library"
    description = (
        "Library preferences are planned for a later version. MediaHub does not "
        "manage a personal library yet."
    )
    planned_options = (
        "Add and organise library folders (planned)",
        "Organise imported titles automatically (planned)",
        "Handle duplicate titles (planned)",
        "Back up and restore the library (planned)",
    )
