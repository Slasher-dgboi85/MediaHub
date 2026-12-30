"""Playback settings page: placeholder for the future video player."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class PlaybackPage(PlaceholderSettingsPage):
    """Planned playback preferences."""

    section_id = "playback"
    title = "Playback"
    description = (
        "Playback settings are planned for the video player stage. Media playback "
        "is not available in this version."
    )
    planned_options = (
        "Remember the playback position (planned)",
        "Play the next episode automatically (planned)",
        "Default video quality (planned)",
        "Subtitle preferences (planned)",
        "Skip intros and outros (planned)",
    )
