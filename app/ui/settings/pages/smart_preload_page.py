"""Smart Preload settings page: placeholder for future preload behaviour."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class SmartPreloadPage(PlaceholderSettingsPage):
    """Planned Smart Preload preferences."""

    section_id = "smart-preload"
    title = "Smart Preload"
    description = (
        "Smart Preload is planned for a later version. MediaHub does not download "
        "content in the background in this version."
    )
    planned_options = (
        "Enable Smart Preload (planned)",
        "Preload the next episodes (planned)",
        "Preload the next chapters (planned)",
        "Limit preload storage (planned)",
        "Preload only on a metered connection setting (planned)",
    )
