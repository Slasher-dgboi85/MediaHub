"""TTS settings page: placeholder for future narration."""

from __future__ import annotations

from app.ui.settings.pages.base import PlaceholderSettingsPage


class TtsPage(PlaceholderSettingsPage):
    """Planned text-to-speech preferences."""

    section_id = "tts"
    title = "TTS"
    description = (
        "Text-to-speech narration is planned for a later version. MediaHub does not "
        "read text aloud in this version."
    )
    planned_options = (
        "Enable text-to-speech narration (planned)",
        "Voice selection (planned)",
        "Speech rate (planned)",
        "Narration language (planned)",
        "Use offline voices (planned)",
    )
