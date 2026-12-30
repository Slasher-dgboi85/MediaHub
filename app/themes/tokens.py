"""Semantic colour tokens used by every MediaHub theme.

Tokens describe the role of a colour, not a page or a widget.  A button reads
the ``button`` and ``button_text`` tokens; a panel reads ``surface`` and
``border``.  Every theme must define every token in :data:`REQUIRED_TOKENS`.
"""

from __future__ import annotations

from enum import StrEnum

from app.core.errors import ThemeError


class SemanticToken(StrEnum):
    """The semantic colour roles that every theme must define."""

    BACKGROUND = "background"
    SIDEBAR = "sidebar"
    SURFACE = "surface"
    SURFACE_HOVER = "surface_hover"
    PRIMARY = "primary"
    SECONDARY = "secondary"
    BUTTON = "button"
    BUTTON_TEXT = "button_text"
    BORDER = "border"
    TEXT_PRIMARY = "text_primary"
    TEXT_SECONDARY = "text_secondary"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


REQUIRED_TOKENS: tuple[SemanticToken, ...] = tuple(SemanticToken)
"""All required tokens in a stable order."""

TOKEN_NAMES: tuple[str, ...] = tuple(token.value for token in REQUIRED_TOKENS)
"""Token names as text in the same stable order."""

TOKEN_DESCRIPTIONS: dict[SemanticToken, str] = {
    SemanticToken.BACKGROUND: "Main application background behind pages.",
    SemanticToken.SIDEBAR: "Navigation sidebar background.",
    SemanticToken.SURFACE: "Cards, panels, dialogs and input backgrounds.",
    SemanticToken.SURFACE_HOVER: "Background of a surface or item under the pointer.",
    SemanticToken.PRIMARY: "Main accent colour for links, focus and highlights.",
    SemanticToken.SECONDARY: "Second accent colour for less important highlights.",
    SemanticToken.BUTTON: "Background of primary buttons.",
    SemanticToken.BUTTON_TEXT: "Text and icon colour on primary buttons.",
    SemanticToken.BORDER: "Lines around cards, panels, inputs and dividers.",
    SemanticToken.TEXT_PRIMARY: "Normal body text and headings.",
    SemanticToken.TEXT_SECONDARY: "Muted text, captions and helper labels.",
    SemanticToken.SUCCESS: "Positive state and success messages.",
    SemanticToken.WARNING: "Caution state and warning messages.",
    SemanticToken.ERROR: "Error state and error messages.",
}
"""Short explanation of each token, for documentation and future UI editors."""


class UnknownTokenError(ThemeError):
    """A colour token name is not part of :class:`SemanticToken`."""


def coerce_token(value: SemanticToken | str) -> SemanticToken:
    """Return ``value`` as a :class:`SemanticToken`.

    Raises
    ------
    UnknownTokenError
        When ``value`` is not a known token name.
    """
    if isinstance(value, SemanticToken):
        return value
    if isinstance(value, str):
        try:
            return SemanticToken(value)
        except ValueError:
            pass
    raise UnknownTokenError(
        "Unknown colour token.",
        details=f"got {value!r}; valid tokens: " + ", ".join(TOKEN_NAMES),
    )
