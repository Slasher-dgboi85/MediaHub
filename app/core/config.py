"""Application configuration for MediaHub.

How the configuration works
---------------------------
1. ``config/defaults.json`` (shipped with the application) holds the default
   values.  The frozen dataclasses in this module describe the same values with
   types and are used for validation.
2. ``ConfigManager.load()`` reads the defaults file, then merges the user's
   ``settings.json`` from the user configuration folder on top of it.
3. Every value is validated.  Unknown options are ignored with a warning.
4. If the user's file is not valid JSON or contains invalid values, the old
   file is kept as a backup, the defaults are written again and a warning is
   recorded.  The application always starts with a usable configuration.

The settings file is written atomically: the new content goes to a temporary
file first and then replaces the old file in one step.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Mapping

from app.core.errors import ConfigurationError
from app.core.paths import AppPaths

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
"""Version of the settings file layout.  Raise it when the layout changes."""

_WINDOW_SIZE_MIN = 640
_WINDOW_SIZE_MAX = 16384
_MIN_WINDOW_DIMENSION = 320
_FORBIDDEN_FILENAME_CHARS = set('/\\:*?"<>|')
_LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


# ---------------------------------------------------------------------------
# Reading and validating JSON values
# ---------------------------------------------------------------------------


class _SectionReader:
    """Read validated values from one section of a settings mapping.

    Problems are not raised immediately.  They are collected in ``errors``
    (invalid values) or ``warnings`` (unknown options) so that the caller can
    report all problems of a file at once.
    """

    def __init__(
        self,
        section: str,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> None:
        self._section = section
        self._data = data
        self._errors = errors
        self._warnings = warnings

    def _problem(self, key: str, message: str) -> None:
        self._errors.append(f"{self._section}.{key}: {message}")

    def ignore_unknown(self, known: frozenset[str]) -> None:
        """Record a warning for keys that are not part of the section."""
        for key in sorted(set(self._data) - known):
            self._warnings.append(f"{self._section}.{key}: unknown option ignored")

    def boolean(self, key: str, default: bool) -> bool:
        value = self._data.get(key, default)
        if not isinstance(value, bool):
            self._problem(key, "expected true or false")
            return default
        return value

    def integer(
        self,
        key: str,
        default: int,
        *,
        minimum: int | None = None,
        maximum: int | None = None,
    ) -> int:
        value = self._data.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int):
            self._problem(key, "expected a whole number")
            return default
        return self._check_range(key, value, default, minimum, maximum)

    def _check_range(
        self,
        key: str,
        value: int,
        default: int,
        minimum: int | None,
        maximum: int | None,
    ) -> int:
        if minimum is not None and value < minimum:
            self._problem(key, f"must be at least {minimum}")
            return default
        if maximum is not None and value > maximum:
            self._problem(key, f"must be at most {maximum}")
            return default
        return value

    def text(
        self,
        key: str,
        default: str,
        *,
        max_length: int = 200,
        choices: tuple[str, ...] | None = None,
        upper: bool = False,
    ) -> str:
        value = self._data.get(key, default)
        if not isinstance(value, str):
            self._problem(key, "expected text")
            return default
        value = value.strip()
        if upper:
            value = value.upper()
        if not value:
            self._problem(key, "must not be empty")
            return default
        if len(value) > max_length:
            self._problem(key, f"must be at most {max_length} characters")
            return default
        if choices is not None and value not in choices:
            self._problem(key, "must be one of: " + ", ".join(choices))
            return default
        return value

    def optional_path(self, key: str, default: str | None = None) -> str | None:
        """Read a folder setting.  ``null`` or an empty text means "not set"."""
        value = self._data.get(key, default)
        if value is None:
            return None
        if not isinstance(value, str):
            self._problem(key, "expected text or null")
            return default
        value = value.strip()
        return value or None


# ---------------------------------------------------------------------------
# Configuration sections
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ApplicationConfig:
    """Name and version reported by the running application."""

    name: str = "MediaHub"
    version: str = "1.0.0a1"

    _FIELDS: ClassVar[frozenset[str]] = frozenset({"name", "version"})

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "ApplicationConfig":
        reader = _SectionReader("application", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        return cls(
            name=reader.text("name", "MediaHub", max_length=80),
            version=reader.text("version", "1.0.0a1", max_length=40),
        )


@dataclass(frozen=True)
class GeneralConfig:
    """General application preferences."""

    language: str = "en"
    confirm_on_exit: bool = False

    _FIELDS: ClassVar[frozenset[str]] = frozenset({"language", "confirm_on_exit"})

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "GeneralConfig":
        reader = _SectionReader("general", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        return cls(
            language=reader.text("language", "en", max_length=35),
            confirm_on_exit=reader.boolean("confirm_on_exit", False),
        )


@dataclass(frozen=True)
class AppearanceConfig:
    """Appearance preferences.  The theme engine is added in Version 1.0-C."""

    theme: str = "default-dark"

    _FIELDS: ClassVar[frozenset[str]] = frozenset({"theme"})

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "AppearanceConfig":
        reader = _SectionReader("appearance", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        theme = reader.text("theme", "default-dark", max_length=64)
        if theme in {".", ".."} or any(char in _FORBIDDEN_FILENAME_CHARS for char in theme):
            errors.append("appearance.theme: theme name contains characters that are not allowed")
            theme = "default-dark"
        return cls(theme=theme)


@dataclass(frozen=True)
class WindowConfig:
    """Main window size limits and behaviour."""

    width: int = 1280
    height: int = 800
    min_width: int = 960
    min_height: int = 600
    start_maximized: bool = False
    remember_geometry: bool = True

    _FIELDS: ClassVar[frozenset[str]] = frozenset(
        {"width", "height", "min_width", "min_height", "start_maximized", "remember_geometry"}
    )

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "WindowConfig":
        reader = _SectionReader("window", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        width = reader.integer("width", 1280, minimum=_WINDOW_SIZE_MIN, maximum=_WINDOW_SIZE_MAX)
        height = reader.integer("height", 800, minimum=_WINDOW_SIZE_MIN, maximum=_WINDOW_SIZE_MAX)
        min_width = reader.integer("min_width", 960, minimum=_MIN_WINDOW_DIMENSION, maximum=_WINDOW_SIZE_MAX)
        min_height = reader.integer("min_height", 600, minimum=_MIN_WINDOW_DIMENSION, maximum=_WINDOW_SIZE_MAX)
        if min_width > width:
            errors.append("window.min_width: must not be larger than window.width")
        if min_height > height:
            errors.append("window.min_height: must not be larger than window.height")
        return cls(
            width=width,
            height=height,
            min_width=min_width,
            min_height=min_height,
            start_maximized=reader.boolean("start_maximized", False),
            remember_geometry=reader.boolean("remember_geometry", True),
        )


@dataclass(frozen=True)
class StartupConfig:
    """Preferences for starting MediaHub."""

    launch_at_login: bool = False
    start_minimized_to_tray: bool = False
    restore_last_page: bool = True
    last_page: str = "home"

    _FIELDS: ClassVar[frozenset[str]] = frozenset(
        {"launch_at_login", "start_minimized_to_tray", "restore_last_page", "last_page"}
    )

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "StartupConfig":
        reader = _SectionReader("startup", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        return cls(
            launch_at_login=reader.boolean("launch_at_login", False),
            start_minimized_to_tray=reader.boolean("start_minimized_to_tray", False),
            restore_last_page=reader.boolean("restore_last_page", True),
            last_page=reader.text("last_page", "home", max_length=40),
        )


@dataclass(frozen=True)
class TrayConfig:
    """System tray and background behaviour preferences (Version 1.0-G).

    ``minimize_to_tray`` hides the window in the tray when the window is
    minimized while background tasks are active.  ``close_to_tray_when_active``
    hides the window in the tray when the window is closed while background
    tasks are active.  ``confirm_exit_with_active_tasks`` asks before an
    explicit exit stops active tasks.  Older settings files without the newer
    options stay compatible: missing options use these defaults.
    """

    enabled: bool = True
    minimize_to_tray: bool = True
    close_to_tray_when_active: bool = True
    show_notifications: bool = True
    confirm_exit_with_active_tasks: bool = True

    _FIELDS: ClassVar[frozenset[str]] = frozenset(
        {
            "enabled",
            "minimize_to_tray",
            "close_to_tray_when_active",
            "show_notifications",
            "confirm_exit_with_active_tasks",
        }
    )

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "TrayConfig":
        reader = _SectionReader("tray", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        return cls(
            enabled=reader.boolean("enabled", True),
            minimize_to_tray=reader.boolean("minimize_to_tray", True),
            close_to_tray_when_active=reader.boolean("close_to_tray_when_active", True),
            show_notifications=reader.boolean("show_notifications", True),
            confirm_exit_with_active_tasks=reader.boolean("confirm_exit_with_active_tasks", True),
        )


@dataclass(frozen=True)
class StorageConfig:
    """Storage folder overrides.

    ``None`` means "use the operating system's default folder for this user".
    A folder override must be an absolute path or start with ``~``.
    """

    data_dir: str | None = None
    cache_dir: str | None = None
    logs_dir: str | None = None
    database_filename: str = "mediahub.db"

    _FIELDS: ClassVar[frozenset[str]] = frozenset({"data_dir", "cache_dir", "logs_dir", "database_filename"})

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "StorageConfig":
        reader = _SectionReader("storage", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        filename = reader.text("database_filename", "mediahub.db", max_length=128)
        if filename in {".", ".."} or any(char in _FORBIDDEN_FILENAME_CHARS for char in filename):
            errors.append("storage.database_filename: must be a plain file name without folders")
            filename = "mediahub.db"
        return cls(
            data_dir=reader.optional_path("data_dir"),
            cache_dir=reader.optional_path("cache_dir"),
            logs_dir=reader.optional_path("logs_dir"),
            database_filename=filename,
        )


@dataclass(frozen=True)
class LoggingConfig:
    """Log file settings."""

    level: str = "INFO"
    max_bytes: int = 1_048_576
    backup_count: int = 3

    _FIELDS: ClassVar[frozenset[str]] = frozenset({"level", "max_bytes", "backup_count"})

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "LoggingConfig":
        reader = _SectionReader("logging", data, errors, warnings)
        reader.ignore_unknown(cls._FIELDS)
        return cls(
            level=reader.text("level", "INFO", choices=_LOG_LEVELS, upper=True),
            max_bytes=reader.integer("max_bytes", 1_048_576, minimum=1024, maximum=104_857_600),
            backup_count=reader.integer("backup_count", 3, minimum=0, maximum=50),
        )


_SECTION_TYPES: dict[str, Any] = {
    "application": ApplicationConfig,
    "general": GeneralConfig,
    "appearance": AppearanceConfig,
    "window": WindowConfig,
    "startup": StartupConfig,
    "tray": TrayConfig,
    "storage": StorageConfig,
    "logging": LoggingConfig,
}


# ---------------------------------------------------------------------------
# Complete configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AppConfig:
    """Complete MediaHub configuration.

    Build it with :meth:`from_mapping` or :meth:`defaults`.  Use
    :meth:`to_dict` to get plain data that can be written as JSON.
    """

    schema_version: int = SCHEMA_VERSION
    application: ApplicationConfig = field(default_factory=ApplicationConfig)
    general: GeneralConfig = field(default_factory=GeneralConfig)
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    window: WindowConfig = field(default_factory=WindowConfig)
    startup: StartupConfig = field(default_factory=StartupConfig)
    tray: TrayConfig = field(default_factory=TrayConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    _SECTIONS: ClassVar[tuple[str, ...]] = (
        "application",
        "general",
        "appearance",
        "window",
        "startup",
        "tray",
        "storage",
        "logging",
    )

    @classmethod
    def defaults(cls) -> "AppConfig":
        """Return the built-in default configuration."""
        return cls.from_mapping({}, errors=[], warnings=[])

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        errors: list[str],
        warnings: list[str],
    ) -> "AppConfig":
        """Build a configuration from a mapping.

        Invalid values are replaced by their default.  Every problem is added
        to ``errors`` as a message like ``"window.width: must be at least 640"``.
        Unknown sections and options are added to ``warnings``.
        """
        if not isinstance(data, Mapping):
            errors.append("settings: expected a JSON object at the top level")
            return cls.defaults()

        schema_version = data.get("schema_version", SCHEMA_VERSION)
        if isinstance(schema_version, bool) or schema_version != SCHEMA_VERSION:
            errors.append(f"schema_version: expected {SCHEMA_VERSION}")

        known_keys = set(cls._SECTIONS) | {"schema_version"}
        for key in sorted(set(data) - known_keys):
            warnings.append(f"{key}: unknown section ignored")

        sections: dict[str, Any] = {}
        for name in cls._SECTIONS:
            raw_section = data.get(name, {})
            if not isinstance(raw_section, Mapping):
                errors.append(f"{name}: expected a JSON object")
                raw_section = {}
            sections[name] = _SECTION_TYPES[name].from_mapping(raw_section, errors, warnings)

        return cls(schema_version=SCHEMA_VERSION, **sections)

    def to_dict(self) -> dict[str, Any]:
        """Return the configuration as nested dictionaries and lists."""
        result: dict[str, Any] = {"schema_version": self.schema_version}
        for name in self._SECTIONS:
            result[name] = asdict(getattr(self, name))
        return result

    def resolve_paths(self, base_paths: AppPaths) -> AppPaths:
        """Return ``base_paths`` with the configured storage folders applied.

        Raises
        ------
        ConfigurationError
            When a storage folder is not an absolute path.
        """
        data_dir = _resolve_storage_folder(self.storage.data_dir, "storage.data_dir")
        cache_dir = _resolve_storage_folder(self.storage.cache_dir, "storage.cache_dir")
        logs_dir = _resolve_storage_folder(self.storage.logs_dir, "storage.logs_dir")
        return base_paths.with_overrides(data_dir=data_dir, cache_dir=cache_dir, logs_dir=logs_dir)


def _resolve_storage_folder(value: str | None, key: str) -> Path | None:
    """Turn a storage folder setting into an absolute path, or ``None``."""
    if value is None:
        return None
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise ConfigurationError(
            f"{key} must be an absolute path or start with '~'",
            details=f"value: {value!r}",
        )
    return candidate


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------


def _read_json_object(path: Path, description: str) -> tuple[dict[str, Any] | None, str | None]:
    """Read a JSON file that must contain an object.

    Returns ``(data, None)`` on success or ``(None, message)`` on failure.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, f"The {description} {path.name} does not exist."
    except OSError as exc:
        return None, f"The {description} {path.name} cannot be read: {exc}."
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"The {description} {path.name} is not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})."
    if not isinstance(data, dict):
        return None, f"The {description} {path.name} must contain a JSON object."
    return data, None


def _deep_merge(defaults: Mapping[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Return ``defaults`` with ``overrides`` merged on top.

    Sections (nested objects) are merged key by key.  Other values replace the
    default value.  Keys that are not in ``defaults`` are kept, so that
    :meth:`AppConfig.from_mapping` can report them as unknown options.
    """
    merged: dict[str, Any] = dict(defaults)
    for key, value in overrides.items():
        default_value = defaults.get(key)
        if isinstance(default_value, Mapping) and isinstance(value, Mapping):
            merged[key] = _deep_merge(default_value, value)
        else:
            merged[key] = value
    return merged


# ---------------------------------------------------------------------------
# Configuration manager
# ---------------------------------------------------------------------------


class ConfigManager:
    """Load, validate, repair and save the MediaHub settings file.

    Typical use::

        manager = ConfigManager(AppPaths.default())
        config = manager.load()
        paths = manager.paths      # includes storage overrides
    """

    def __init__(self, paths: AppPaths, *, defaults_file: Path | None = None) -> None:
        self._base_paths = paths
        self._defaults_file = Path(defaults_file) if defaults_file is not None else paths.defaults_file
        self._config: AppConfig | None = None
        self._paths = paths
        self._warnings: list[str] = []

    # -- Properties -------------------------------------------------------

    @property
    def settings_file(self) -> Path:
        """The user's settings file."""
        return self._base_paths.settings_file

    @property
    def config(self) -> AppConfig:
        """The loaded configuration.  Raises if :meth:`load` was not called."""
        if self._config is None:
            raise ConfigurationError("Configuration is not loaded. Call load() first.")
        return self._config

    @property
    def paths(self) -> AppPaths:
        """The user folders that are in use (with storage overrides applied)."""
        return self._paths

    @property
    def warnings(self) -> list[str]:
        """Problems found during the last load or save, as readable messages."""
        return list(self._warnings)

    @property
    def database_file(self) -> Path:
        """Full path of the SQLite database file (used from Version 1.0-B)."""
        return self.paths.data_dir / self.config.storage.database_filename

    # -- Public operations ------------------------------------------------

    def load_defaults(self) -> AppConfig:
        """Return the bundled defaults without reading the user's file."""
        return self._read_defaults()[1]

    def load(self) -> AppConfig:
        """Load the configuration and prepare the user folders.

        * A missing settings file is created from the defaults.
        * A broken settings file is kept as a backup and replaced by the defaults.
        * Unknown options are ignored and listed in :attr:`warnings`.

        Raises
        ------
        ConfigurationError
            When the bundled defaults file is missing or invalid, or when the
            user folders cannot be created.
        """
        defaults_data, defaults = self._read_defaults()
        self._warnings = []
        settings_file = self._base_paths.settings_file
        config = defaults

        try:
            settings_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ConfigurationError(
                "Cannot create the settings folder.",
                details=f"{settings_file.parent}: {exc}",
            ) from exc

        if not settings_file.exists():
            logger.info("No user settings file found. Creating default settings at %s", settings_file)
            self._write_settings(settings_file, defaults)
        else:
            settings_data, problem = _read_json_object(settings_file, "settings file")
            if problem is None and settings_data is not None:
                merged = _deep_merge(defaults_data, settings_data)
                errors: list[str] = []
                candidate = AppConfig.from_mapping(merged, errors, self._warnings)
                if errors:
                    problem = "The settings file contains invalid values: " + "; ".join(errors) + "."
                else:
                    config = candidate
            if problem is not None:
                backup = self._backup_settings_file(settings_file)
                self._warnings.append(
                    f"{problem} The old file was kept as {backup.name} and the defaults were restored."
                )
                logger.warning("%s The old file was kept as %s and the defaults were restored.", problem, backup)
                self._write_settings(settings_file, defaults)
                config = defaults

        return self._apply(config)

    def save(self, config: AppConfig) -> None:
        """Validate, write and apply a configuration.

        Raises
        ------
        ConfigurationError
            When the configuration is invalid or the file cannot be written.
        """
        errors: list[str] = []
        validated = AppConfig.from_mapping(config.to_dict(), errors, [])
        if errors:
            raise ConfigurationError(
                "Refusing to save an invalid configuration.",
                details="; ".join(errors),
            )
        self._write_settings(self._base_paths.settings_file, validated)
        self._apply(validated)

    def reset_to_defaults(self) -> AppConfig:
        """Overwrite the settings file with the bundled defaults and return them."""
        _, defaults = self._read_defaults()
        self._write_settings(self._base_paths.settings_file, defaults)
        self._warnings = []
        logger.info("Settings were reset to the defaults.")
        self._apply(defaults)
        return defaults

    # -- Internal helpers -------------------------------------------------

    def _read_defaults(self) -> tuple[dict[str, Any], AppConfig]:
        """Read and validate the bundled defaults file."""
        data, problem = _read_json_object(self._defaults_file, "defaults file")
        if problem is not None or data is None:
            raise ConfigurationError(
                "The bundled defaults file cannot be used.",
                details=problem or str(self._defaults_file),
            )
        errors: list[str] = []
        config = AppConfig.from_mapping(data, errors, [])
        if errors:
            raise ConfigurationError(
                "The bundled defaults file is invalid.",
                details="; ".join(errors),
            )
        return data, config

    def _apply(self, config: AppConfig) -> AppConfig:
        """Resolve storage overrides, create the user folders, store and return the config."""
        try:
            paths = config.resolve_paths(self._base_paths)
        except ConfigurationError as exc:
            self._warnings.append(f"{exc}. The default folders are used instead.")
            logger.warning("%s The default folders are used instead.", exc)
            config = replace(config, storage=StorageConfig())
            paths = config.resolve_paths(self._base_paths)

        try:
            paths.ensure_user_directories()
        except OSError as exc:
            raise ConfigurationError(
                "Cannot create the MediaHub user folders.",
                details=str(exc),
            ) from exc

        self._config = config
        self._paths = paths
        return config

    def _write_settings(self, destination: Path, config: AppConfig) -> None:
        """Write ``config`` to ``destination`` atomically."""
        payload = json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n"
        temp_file = destination.with_name(destination.name + ".tmp")
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp_file.write_text(payload, encoding="utf-8")
            os.replace(temp_file, destination)
        except OSError as exc:
            try:
                temp_file.unlink(missing_ok=True)
            except OSError:
                pass
            raise ConfigurationError(
                "Cannot write the settings file.",
                details=f"{destination}: {exc}",
            ) from exc

    def _backup_settings_file(self, settings_file: Path) -> Path:
        """Move a broken settings file to a new backup name and return that path."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = settings_file.with_name(f"{settings_file.stem}.invalid-{stamp}{settings_file.suffix}")
        counter = 1
        while backup.exists():
            backup = settings_file.with_name(f"{settings_file.stem}.invalid-{stamp}-{counter}{settings_file.suffix}")
            counter += 1
        try:
            os.replace(settings_file, backup)
        except OSError as exc:
            raise ConfigurationError(
                "Cannot keep a backup of the broken settings file.",
                details=f"{settings_file}: {exc}",
            ) from exc
        return backup
