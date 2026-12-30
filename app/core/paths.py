"""Application path management for MediaHub.

Two kinds of folders exist:

* **Application folders** - the source code, bundled defaults and assets.  They
  are read-only while the application runs.
* **User folders** - settings, database, cache and logs.  They live in the
  per-user folders of the operating system, outside the source tree:

  ==========  ==========================================  ==========================================
  Platform    Settings                                    Data (database, logs)
  ==========  ==========================================  ==========================================
  Windows     ``%APPDATA%\\MediaHub``                      ``%LOCALAPPDATA%\\MediaHub``
  Linux       ``~/.config/MediaHub``                      ``~/.local/share/MediaHub``
  macOS       ``~/Library/Application Support/MediaHub``  ``~/Library/Application Support/MediaHub``
  ==========  ==========================================  ==========================================

  The environment variable ``MEDIAHUB_HOME`` replaces the layout with
  ``<home>/config``, ``<home>/data``, ``<home>/cache`` and ``<home>/logs``.
  This is useful for a portable copy and for automated tests.

No machine-specific absolute path is written in the code.  All paths are built
from the user's home folder, the environment or the location of this file.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

APP_DIR_NAME = "MediaHub"
"""Folder name used under the user's configuration and data folders."""

ENV_HOME = "MEDIAHUB_HOME"
"""Environment variable that moves all user folders under one custom folder."""


def _default_app_root() -> Path:
    """Return the project root (the folder that holds ``main.py``)."""
    # This file is <root>/app/core/paths.py, so the root is three levels up.
    return Path(__file__).resolve().parents[2]


def _windows_dirs(home: Path) -> tuple[Path, Path, Path, Path]:
    """Return settings, data, cache and log folders for Windows."""
    roaming = os.environ.get("APPDATA")
    local = os.environ.get("LOCALAPPDATA")
    roaming_base = Path(roaming) if roaming else home / "AppData" / "Roaming"
    local_base = Path(local) if local else home / "AppData" / "Local"
    config_dir = roaming_base / APP_DIR_NAME
    data_dir = local_base / APP_DIR_NAME
    return config_dir, data_dir, data_dir / "cache", data_dir / "logs"


def _macos_dirs(home: Path) -> tuple[Path, Path, Path, Path]:
    """Return settings, data, cache and log folders for macOS."""
    support = home / "Library" / "Application Support" / APP_DIR_NAME
    cache_dir = home / "Library" / "Caches" / APP_DIR_NAME
    return support, support, cache_dir, support / "logs"


def _linux_dirs(home: Path) -> tuple[Path, Path, Path, Path]:
    """Return settings, data, cache and log folders for Linux and other Unix systems."""
    config_dir = home / ".config" / APP_DIR_NAME
    data_dir = home / ".local" / "share" / APP_DIR_NAME
    cache_dir = home / ".cache" / APP_DIR_NAME
    return config_dir, data_dir, cache_dir, data_dir / "logs"


def _user_dirs(home: Path, platform: str) -> tuple[Path, Path, Path, Path]:
    """Return the four user folders for the given home folder and platform name."""
    if platform.startswith("win"):
        return _windows_dirs(home)
    if platform == "darwin":
        return _macos_dirs(home)
    return _linux_dirs(home)


@dataclass(frozen=True)
class AppPaths:
    """All folders and files that MediaHub uses.

    The object is immutable.  Use :meth:`with_overrides` to get a copy with
    different user folders.
    """

    app_root: Path
    config_dir: Path
    data_dir: Path
    cache_dir: Path
    logs_dir: Path

    # -- Constructors -----------------------------------------------------

    @classmethod
    def default(cls, *, app_root: Path | None = None) -> "AppPaths":
        """Build the paths for the current user.

        If the ``MEDIAHUB_HOME`` environment variable is set and not empty, all
        user folders are placed under it.  Otherwise the folders follow the
        layout of the current operating system.
        """
        root = (app_root or _default_app_root()).expanduser().resolve()
        override = os.environ.get(ENV_HOME, "").strip()
        if override:
            home = Path(override).expanduser().resolve()
            return cls(
                app_root=root,
                config_dir=home / "config",
                data_dir=home / "data",
                cache_dir=home / "cache",
                logs_dir=home / "logs",
            )
        return cls.for_user(home=None, app_root=root)

    @classmethod
    def for_user(
        cls,
        home: Path | None = None,
        *,
        app_root: Path | None = None,
        platform: str | None = None,
    ) -> "AppPaths":
        """Build the paths for a given home folder and platform.

        ``platform`` uses the same names as :data:`sys.platform` (``"win32"``,
        ``"darwin"``, ``"linux"``).  Tests use it to check every layout on any
        operating system.  ``MEDIAHUB_HOME`` is ignored here.
        """
        home_path = (home or Path.home()).expanduser()
        config_dir, data_dir, cache_dir, logs_dir = _user_dirs(home_path, platform or sys.platform)
        root = (app_root or _default_app_root()).expanduser().resolve()
        return cls(
            app_root=root,
            config_dir=config_dir,
            data_dir=data_dir,
            cache_dir=cache_dir,
            logs_dir=logs_dir,
        )

    # -- Derived locations ------------------------------------------------

    @property
    def bundled_config_dir(self) -> Path:
        """Folder with ``defaults.json`` shipped with the application."""
        return self.app_root / "config"

    @property
    def defaults_file(self) -> Path:
        """Bundled default settings (read-only)."""
        return self.bundled_config_dir / "defaults.json"

    @property
    def settings_file(self) -> Path:
        """The user's settings file."""
        return self.config_dir / "settings.json"

    @property
    def database_file(self) -> Path:
        """Default SQLite database file."""
        return self.data_dir / "mediahub.db"

    @property
    def log_file(self) -> Path:
        """Main log file."""
        return self.logs_dir / "mediahub.log"

    @property
    def assets_dir(self) -> Path:
        """Folder with icons, images and style sheets."""
        return self.app_root / "assets"

    # -- Operations -------------------------------------------------------

    def ensure_user_directories(self) -> None:
        """Create the four user folders if they do not exist yet.

        Raises ``OSError`` when a folder cannot be created (for example because
        the disk is full or the user has no permission).
        """
        for directory in (self.config_dir, self.data_dir, self.cache_dir, self.logs_dir):
            directory.mkdir(parents=True, exist_ok=True)

    def with_overrides(
        self,
        *,
        data_dir: Path | None = None,
        cache_dir: Path | None = None,
        logs_dir: Path | None = None,
    ) -> "AppPaths":
        """Return a copy with the given user folders replaced.

        ``None`` keeps the current folder.  The application folders never change.
        """
        return replace(
            self,
            data_dir=Path(data_dir) if data_dir is not None else self.data_dir,
            cache_dir=Path(cache_dir) if cache_dir is not None else self.cache_dir,
            logs_dir=Path(logs_dir) if logs_dir is not None else self.logs_dir,
        )
