"""System tray support for MediaHub (Version 1.0-G).

* :mod:`app.ui.tray.tray_icon` - :class:`TrayController` with the tray icon,
  the context menu, notifications and status updates.
* The tray icon picture is created in :mod:`app.ui.theme_application` (the one
  module that may hold colour values) or is loaded from ``assets/icons``.
"""

from __future__ import annotations

from app.ui.tray.tray_icon import TrayController

__all__ = ["TrayController"]
