"""Sources settings page: placeholder for the future Source Manager."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class SourcesPage(PlaceholderSettingsPage):
    """Information page for the planned Source Manager."""

    section_id = "sources"
    title = "Sources"
    description = (
        "Source Manager is planned for a later stage. MediaHub does not detect, add, "
        "enable or scrape sources in this version. No website login or access control "
        "is bypassed at any time."
    )
    planned_options = (
        "Enable Source Manager (planned)",
        "Add and configure content sources (planned)",
        "Detect available sources automatically (planned)",
        "Check source health periodically (planned)",
    )
