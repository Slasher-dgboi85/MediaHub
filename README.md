# MediaHub

MediaHub is a local-first Windows desktop application for discovering, watching
and reading anime, movies, TV series, manga, manhwa and novels in one place.
It is written in Python. The desktop interface will use PySide6, and personal
data is stored in a local SQLite database.

> **Current status: Version 1.0-C — Theme Engine and Appearance Foundation.**
> Version 1.0-A (paths, configuration, logging, error types, package layout) and
> Version 1.0-B (SQLite database layer with SQLAlchemy 2.x) are complete.
> Version 1.0-C adds the theme engine, semantic colour tokens, the Light, Dark
> and Pure Black Mode built-in themes, and WCAG contrast warnings.
> **The graphical interface does not exist yet.** It is added in a later stage
> of Version 1.0.

## What works now

- `main.py` loads the configuration, prepares the user folders, starts the log
  file, creates or upgrades the database, loads the theme engine with the
  saved theme selection and prints a short status message. It supports
  `--check` and `--version`.
- `app.core.paths` finds the application folders and the per-user folders for
  settings, data, cache and logs on Windows, Linux and macOS.
- `app.core.config` loads the JSON defaults, merges the user's `settings.json`,
  validates every value, repairs broken files with a backup, and saves changes
  atomically.
- `app.core.logging_setup` writes a rotating log file.
- `app.core.errors` holds the error types and the global exception hook.
- `app.database` creates the SQLite database, manages sessions and stores the
  models listed under "Database" below.
- `app.themes` is the theme engine: semantic colour tokens, colour utilities,
  theme definitions, WCAG contrast checking, the built-in themes including
  Pure Black Mode, user theme file loading and `ThemeManager`. See "Theme
  engine" below.
- Empty package folders (`ui`, `source_manager`, `media`, `tts`, `background`)
  keep the planned module boundaries. They have no code yet.

## Requirements

- Windows 10 or 11 (64-bit) for the desktop application
- Python 3.11 or 3.12
- SQLAlchemy 2.x (installed from `requirements.txt`)

The theme engine uses only the Python standard library. Version 1.0-C adds no
new package.

## Install and run on Windows

Open **PowerShell** in the folder with `main.py`.

```powershell
# Create and activate a virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install runtime and test packages
pip install -r requirements-dev.txt

# Start MediaHub (creates folders, settings, log and database on first start)
python main.py

# Start, check the setup and exit
python main.py --check

# Print the version
python main.py --version

# Run all tests
python -m pytest
```

If PowerShell blocks the activation script, use
`.\.venv\Scripts\activate.bat` in Command Prompt instead, or run
`Set-ExecutionPolicy -Scope Process RemoteSigned` for the current window only.

## Where MediaHub keeps files

The source folder is read-only at runtime. User files live in the user's
Windows folders:

| Content | Location |
| --- | --- |
| Settings | `%APPDATA%\MediaHub\settings.json` |
| Database | `%LOCALAPPDATA%\MediaHub\mediahub.db` |
| Logs | `%LOCALAPPDATA%\MediaHub\logs\mediahub.log` |
| Cache | `%LOCALAPPDATA%\MediaHub\cache` |
| User theme files (optional) | `%APPDATA%\MediaHub\themes\*.json` |

On Linux the folders are `~/.config/MediaHub`, `~/.local/share/MediaHub` and
`~/.cache/MediaHub`. On macOS they are under `~/Library/Application Support/MediaHub`
and `~/Library/Caches/MediaHub`.

Set the environment variable `MEDIAHUB_HOME` to put all user folders under one
custom folder (portable use and tests). The database then lives in
`<MEDIAHUB_HOME>\data\mediahub.db`:

```powershell
$env:MEDIAHUB_HOME = "D:\MediaHubPortable"
python main.py
```

The `storage` section of the settings can also change the data folder and the
database file name. The database is never stored in the source folder by
default.

## Configuration

`config/defaults.json` holds the default settings. `config/settings.json` is a
reference copy of the same values. The running application reads and writes
**your** `settings.json` in the user settings folder, not the copy in the
project.

| Section | Contents |
| --- | --- |
| `application` | Application name and version |
| `general` | Language, confirm-on-exit |
| `appearance` | Selected theme identifier, for example `light`, `dark` or `pure-black` |
| `window` | Window width, height, minimum size, start maximized, remember geometry |
| `startup` | Start with Windows, start minimized to tray, restore last page |
| `tray` | Tray on/off, minimize to tray, close to tray when work is active, notifications |
| `storage` | Optional folder overrides (`null` = operating system default) and the database file name |
| `logging` | Log level, maximum log file size, number of old log files |

How loading works:

1. The defaults file is read and validated.
2. Your `settings.json` is merged on top of the defaults, section by section.
3. Every value is checked. An unknown option is ignored and listed as a warning.
4. If the file is not valid JSON or contains an invalid value, MediaHub keeps
   the old file as `settings.invalid-<date>-<time>.json`, writes the defaults
   again and continues. The application always starts with a usable setup.
5. A storage folder override must be an absolute path or start with `~`. A
   relative path is refused and the default folder is used.

Example: use a custom data folder on Windows (note the double backslashes in JSON):

```json
"storage": {
  "data_dir": "D:\\MediaHubData",
  "cache_dir": null,
  "logs_dir": null,
  "database_filename": "mediahub.db"
}
```

## Theme engine

Version 1.0-C adds a central theme engine. It is the only place that defines
colours. Future pages and widgets read colours by semantic token from
`ThemeManager` and never use their own HEX values. The theme package uses only
the Python standard library and does not need PySide6 or a display.

### Architecture

```text
app/themes/
    __init__.py      Public exports
    tokens.py        SemanticToken and the required token list
    colors.py        HEX/RGB validation, normalization and conversion
    definition.py    Theme object, validation, to_dict() and from_dict()
    contrast.py      Relative luminance, WCAG contrast ratio, warnings
    defaults.py      Built-in Light, Dark and Pure Black Mode themes
    storage.py       Read-only loading of user theme JSON files
    manager.py       ThemeManager: load, list, select, switch, colours
```

- A `Theme` is immutable and is checked when it is created. It holds an
  identifier, a display name, an optional description, a category
  (`light`, `dark`, `pure_black` or `custom`), the 14 semantic colours, a
  `built_in` flag, a format version (`format_version = 1`) and optional
  metadata.
- `Theme.from_dict()` reads plain data (for example JSON) and
  `Theme.to_dict()` writes it again. Extra fields that this version does not
  know are kept in `metadata` and written back, so newer theme data does not
  lose information.
- Theme identifiers use lowercase letters, numbers, `-` and `_`, start with a
  letter or number and have at most 64 characters. Identifiers are
  case-insensitive and stored in lowercase.
- Validation rejects missing required tokens, unknown tokens, invalid HEX
  colours, non-mapping colours, invalid identifiers, names, categories,
  format versions and metadata. It raises `ThemeValidationError` with a clear
  message. Missing or bad colours are never replaced by hidden defaults.
- Built-in themes and user themes use the same `Theme` object and the same
  validation.

### Semantic colour tokens

Every theme must define all 14 tokens in `SemanticToken` / `REQUIRED_TOKENS`.
Tokens name a role, not a page or a widget.

| Token | Purpose |
| --- | --- |
| `background` | Main application background behind pages |
| `sidebar` | Navigation sidebar background |
| `surface` | Cards, panels, dialogs and input backgrounds |
| `surface_hover` | Background of a surface or item under the pointer |
| `primary` | Main accent colour for links, focus and highlights |
| `secondary` | Second accent colour for less important highlights |
| `button` | Background of primary buttons |
| `button_text` | Text and icon colour on primary buttons |
| `border` | Lines around cards, panels, inputs and dividers |
| `text_primary` | Normal body text and headings |
| `text_secondary` | Muted text, captions and helper labels |
| `success` | Positive state and success messages |
| `warning` | Caution state and warning messages |
| `error` | Error state and error messages |

### Built-in themes

| Identifier | Name | Category | Appearance |
| --- | --- | --- | --- |
| `light` | Light | `light` | Light background `#F5F5F7`, white sidebar and panels, dark text `#1C1C1E`, blue button and primary accent `#2563EB` |
| `dark` | Dark | `dark` | Dark background `#121212`, sidebar `#1A1A1A`, panels `#1E1E1E`, light text `#F5F5F5`, secondary text `#B3B3B3`, blue accents |
| `pure-black` | Pure Black Mode | `pure_black` | Black backgrounds and panels, white main text, grey secondary text and grey borders; see below |

The old names `default-light` and `default-dark` are accepted as aliases for
`light` and `dark`. The bundled default setting `appearance.theme` is
`default-dark`, so the active theme on a new installation is Dark (`dark`).

### Pure Black Mode

Pure Black Mode is a separate built-in theme, not the dark theme with a
different background. It has these exact colours:

| Element | Token | Colour |
| --- | --- | --- |
| Background | `background` | `#000000` |
| Sidebar | `sidebar` | `#000000` |
| Surface/cards | `surface` | `#000000` |
| Dialogs/panels | `surface` | `#000000` |
| Main text | `text_primary` | `#FFFFFF` |
| Secondary text | `text_secondary` | `#B3B3B3` |
| Borders | `border` | `#333333` |

The other tokens keep the controls usable without colour decoration:
`surface_hover` is `#1A1A1A` (the only non-black surface, for pointer hover),
`primary` is `#FFFFFF`, `secondary` is `#B3B3B3`, `button` is `#FFFFFF`,
`button_text` is `#000000`, and the functional status colours are `success`
`#4ADE80`, `warning` `#FBBF24` and `error` `#F87171`. There are no gradients
and no decorative coloured backgrounds.

Switching away from Pure Black Mode does not modify or delete any saved theme.
The built-in object is unchanged and user theme files are never touched.

### Theme selection and persistence

The selected theme is stored in the existing user `settings.json` under
`appearance.theme`. The theme engine does not add a second settings file and
does not use the SQLite database. Theme definitions stay separate from
application settings.

```python
from app.themes import ThemeManager

# config_manager.load() has already been called
themes = ThemeManager(config_manager)
themes.load_themes()                     # built-ins, user files, saved selection
themes.set_active_theme("pure-black")    # validated, then saved in settings.json

background = themes.get_color("background")
text = themes.get_color("text_primary")
colours = themes.get_colors()            # all 14 tokens as token-name keys
```

- `ThemeManager` registers the built-in themes. `list_themes()` returns the
  built-ins in display order, then user themes sorted by name. `get_theme()`
  returns a theme and accepts the legacy aliases. `is_builtin()` reports
  whether an identifier is a built-in theme or alias.
- `load_themes()` reloads user theme files, reads the saved selection and
  returns the active theme. `main.py` calls it on every start.
- `set_active_theme()` checks the identifier first. A bad identifier raises
  `UnknownThemeError` and the active theme does not change. The method saves
  the canonical theme identifier to `appearance.theme` and keeps every other
  setting. If the save fails, the active theme does not change. Use
  `persist=False` to switch without writing the settings file.
- If the saved theme is not available, MediaHub logs a warning, uses the
  default theme `dark` and leaves the saved settings unchanged.
- If the saved value has the wrong type (for example a number), the existing
  configuration loader repairs the file with a backup as before.
- A user theme that was selected stays selected after a restart when its file
  is still in the user theme folder.
- User theme files are `*.json` files in the `themes` folder inside the user
  configuration folder. In Version 1.0-C this folder is only read. A bad
  file is skipped with a warning and never stops MediaHub. Identifiers of
  built-in themes and their aliases are reserved for built-in use.
- `ThemeManager.register_theme()` validates and adds one in-memory theme, for
  example a theme created by the Version 1.0-D palette generator. Built-in
  identifiers and aliases cannot be registered; a theme cannot be marked as
  built-in by a user.

### Colour utilities and contrast checking

`app.themes.colors` validates and converts colours:

- `normalize_hex()` returns `#RRGGBB` in upper case and expands the
  three-digit shorthand (`#abc` becomes `#AABBCC`). A leading `#` is required.
- `hex_to_rgb()` and `rgb_to_hex()` convert between HEX and `(red, green,
  blue)` values from 0 to 255.
- `parse_color()`, `is_valid_hex()` and the constants `RGB` and `ColorInput`
  support the other modules.
- Invalid text, a wrong length, a missing `#`, non-HEX characters, a channel
  outside 0-255 and non-whole-number channels raise `ColorError`. `ColorError`
  is both a `ThemeError` and a `ValueError`. No value is changed silently.

`app.themes.contrast` calculates WCAG 2.x contrast:

- `relative_luminance()` converts sRGB channels to linear light and returns a
  value from 0.0 (black) to 1.0 (white).
- `contrast_ratio()` returns `(lighter + 0.05) / (darker + 0.05)`, from 1.0 to
  21.0, and accepts HEX text or RGB values.
- `check_theme_contrast(theme)` checks the pairs in `TEXT_CONTRAST_PAIRS`:
  normal and secondary text each on `background`, `surface`, `sidebar` and
  `surface_hover`; button text on the button; the primary accent on
  `background`, `surface` and `sidebar`; and the three status colours on
  `background`, `surface` and `sidebar`. That is 21 pairs per theme.
- The WCAG AA normal-text target is 4.5:1 (`WCAG_AA_NORMAL_TEXT`). Other
  constants are `WCAG_AA_LARGE_TEXT` (3.0) and `WCAG_AAA_NORMAL_TEXT` (7.0).
  A different threshold can be passed to the check.
- The result is a `ContrastReport` with every `ContrastCheck`, the `failures`,
  `passed`, `has_warnings` and readable `warnings`. A low ratio gives a warning
  but never prevents a user from selecting a theme.
- `ThemeManager.get_contrast_report()` returns the report for the active theme
  or for one named theme, and `ThemeManager.contrast_warnings` returns the
  active theme warnings for future user interface components. `main.py` logs
  these warnings at start.

```python
from app.themes import PURE_BLACK_THEME, check_theme_contrast, contrast_ratio

contrast_ratio("#FFFFFF", "#000000")            # 21.0
report = check_theme_contrast(PURE_BLACK_THEME)
report.passed                                   # True
report.ratio("text_secondary", "background")    # about 10.02
```

All three built-in themes pass all 21 checked pairs at the 4.5:1 target. For
Pure Black Mode, `#FFFFFF` on `#000000` is 21.00:1 and `#B3B3B3` on `#000000`
is 10.02:1. This is a check of these listed pairs only; it is not a claim that
every possible use of every colour is fully WCAG compliant.

### Theme tests

```powershell
python -m pytest tests/test_themes.py tests/test_theme_contrast.py tests/test_theme_manager.py
```

All theme tests use temporary folders and temporary configurations. They never
touch the real user configuration and do not need a display.

### Deferred to Version 1.0-D

- Monochromatic palette generation and colour-wheel logic.
- Base-colour selection, saturation and brightness adjustment and coordinated
  shade generation.
- Individual colour editing with HEX/RGB input, theme duplication, renaming,
  deleting and preview.
- Saving custom themes to the user theme folder (theme files are read-only in
  Version 1.0-C) and the interactive Theme Customizer.
- PySide6 style sheet generation and the interface. No user interface exists
  in Version 1.0-C.

## Database

MediaHub uses one local SQLite file and SQLAlchemy 2.x. There is no remote
backend.

### Architecture

```text
app/database/
    __init__.py      Public exports (Database, models, schema functions)
    base.py          Base class, naming rules, timestamp mixin, enum column type
    engine.py        Engine creation, SQLite settings, error translation
    session.py       Database class: initialize, close, session_scope()
    schema.py        Schema version, table checks, migrations, initialization
    models/
        title.py     MediaType, TitleStatus, Title
        source.py    Source, TitleSource
        library.py   LibraryStatus, LibraryItem
        progress.py  WatchProgress, ReadingProgress
        bookmark.py  Bookmark
        settings.py  UserSetting
```

Usage example:

```python
from app.database import Database, MediaType, Title

database = Database(paths.database_file)
database.initialize()
with database.session_scope() as session:
    session.add(Title(title="Spirited Away", media_type=MediaType.MOVIE))
database.close()
```

- One `Database` object owns one engine and session factory.
- `session_scope()` commits when the block ends without an error, rolls back
  on every error and always closes the session. Use one short block for one
  task.
- SQLAlchemy errors become `DatabaseError`. A broken unique rule becomes
  `DuplicateRecordError`, a subclass of `DatabaseError`.

### SQLite settings

Every connection sets:

- `PRAGMA foreign_keys = ON` - foreign keys are enforced.
- `PRAGMA journal_mode = WAL` - readers do not block a writer.
- `PRAGMA synchronous = NORMAL`.
- `PRAGMA busy_timeout = 5000` - wait up to five seconds for a lock.

SQLAlchemy sends `BEGIN` itself, so schema changes (DDL) are part of a
transaction. A failed migration rolls back completely.

### Models

| Table | Purpose | Important rules |
| --- | --- | --- |
| `titles` | Normalized metadata: title, original title, description, media type, release year, status, language, cover URL, rating, timestamps | Media type must be `anime`, `movie`, `tv_series`, `manga`, `manhwa` or `novel`. Rating 0-10. Release year 1800-2200 |
| `sources` | Registered websites: name, base URL, enabled, supported media categories, priority, timestamps | Name and base URL are unique |
| `title_sources` | Link from a title to an entry on a source: external ID, URL, title, last checked | Same external URL or external ID twice on one source is refused |
| `library_items` | Personal library: library status, favourite flag, user rating, date added, last updated | One entry per title. Rating 0-10 |
| `watch_progress` | Video progress: title, source, episode ID, position in seconds, duration, completed, last watched | Position and duration must not be negative |
| `reading_progress` | Reading progress: title, source, chapter ID, page number, reading position, completed, last read | Page and position must not be negative |
| `bookmarks` | Reading bookmarks: title, chapter ID, page number, reading position, name, created | Page and position must not be negative |
| `user_settings` | Database-backed key/value settings (for feature data, not for the JSON configuration) | Key is unique |
| `schema_version` | One row with the schema version of the file | Always exactly one row, `id = 1` |

Library status values: `watchlist`, `reading_list`, `currently_watching`,
`currently_reading`, `completed`, `dropped`, `paused`.

Relationships:

- A `Title` has many `TitleSource` links, one optional `LibraryItem`, many
  `WatchProgress` rows, many `ReadingProgress` rows and many `Bookmark`s.
  Deleting a title deletes these rows (foreign keys use `ON DELETE CASCADE`).
- A `Source` has many `TitleSource` links. Deleting a source deletes its links.
  Progress rows keep their data and lose only the source reference
  (`ON DELETE SET NULL`).

Timestamps are stored in UTC without time zone information, because SQLite has
no time zone type.

The JSON configuration (`ConfigManager`) stays the owner of window, theme, tray
and storage options. `user_settings` is only for database-backed feature data.

### Database initialization

`Database.initialize()` (and `initialize_database(engine)`) does this:

1. Create the database folder when it does not exist and create the file on
   first use. A file that exists is never recreated.
2. Read the schema version from the `schema_version` table.
3. New (empty) database: create all tables and set the schema version to 1.
4. Current version: check that every expected table exists. Change nothing.
5. Older version: apply the pending migrations. If a step fails, the whole
   upgrade is rolled back and `DatabaseError` is raised. The file stays as it
   was.
6. File from a newer MediaHub version, a file with foreign tables, a missing or
   invalid version row, or a database with missing tables: raise
   `DatabaseError` with a clear message. MediaHub does not change the file.
7. A path that is a folder, a folder that cannot be created, an unreadable file
   or a damaged file: raise `DatabaseError` with the reason.

`main.py` calls `initialize()` on every start, so the database is ready before
any feature uses it.

### Schema versioning and migrations

- `CURRENT_SCHEMA_VERSION` (in `app/database/schema.py`) is the version this
  release expects. It is 1 in Version 1.0-B.
- The version is stored in the table `schema_version` (one row, `id = 1`).
- `MIGRATIONS` is a list of `Migration(version, description, upgrade)` steps.
  Each step brings the database to `version`. Steps run in ascending order
  inside one transaction, and the version number is updated in the same
  transaction.
- Version 1.0-B is the first schema, so there is no older supported version
  and `MIGRATIONS` is empty. When a later release changes the schema, it adds
  one `Migration` entry, for example `Migration(2, "Add ...", _upgrade_to_2)`.
- Downgrades are never applied automatically. A database with a higher version
  is refused with a message that asks the user to update MediaHub.
- The migration runner is tested with temporary test migrations (order, gap
  detection, rollback on failure).

### Inspecting the database safely

1. Close MediaHub first. SQLite with WAL keeps recent changes in the
   `mediahub.db-wal` file until the application closes.
2. Read the file with any SQLite tool, for example the `sqlite3` command line
   or the DB Browser for SQLite application. Open it read-only when you only
   want to look:

```powershell
sqlite3 -readonly "$env:LOCALAPPDATA\MediaHub\mediahub.db" "SELECT version FROM schema_version; SELECT title, media_type FROM titles;"
```

Or copy `mediahub.db` (plus `mediahub.db-wal` and `mediahub.db-shm` when they
exist) to another folder before examining it.

Do not edit the `schema_version` table by hand and do not drop tables. MediaHub
would refuse to open such a file.

### Database tests

```powershell
python -m pytest tests/test_database.py tests/test_database_models.py
```

All database tests use a temporary folder and a temporary SQLite file. They
never touch the real MediaHub database.

### Limitations and assumptions

- Schema version 1 is the first schema; no real migration exists yet.
- The database is one local file for one user. Multi-user use is not supported.
- Tables store metadata, links, progress and library state. No website
  adapters, scraping or media downloading exist yet.
- `WatchProgress` and `ReadingProgress` unique rules include nullable columns.
  SQLite treats `NULL` values as different, so rows with an empty source or
  episode/chapter are not caught by the unique rule. Later code must create
  progress rows through helpers that update an existing row first.
- Timestamps are UTC without time zone. Convert them for display in the UI.

## Project structure

```text
MediaHub/
    main.py                 Entry point
    requirements.txt        Runtime dependencies (SQLAlchemy)
    requirements-dev.txt    Runtime dependencies plus pytest
    pytest.ini              Test configuration
    README.md
    config/
        defaults.json       Default settings shipped with the application
        settings.json       Reference copy of the defaults
    app/
        __init__.py         Application name and version
        core/               Paths, configuration, logging, errors
        database/           SQLite data layer (Version 1.0-B)
            models/         ORM models
        themes/             Theme engine and built-in themes (Version 1.0-C)
        ui/                 Desktop shell, pages, widgets, dialogs (from 1.0-E)
        source_manager/     Source registry and detection (Version 1.3)
            adapters/       One module per website
        media/              Readers and video player (Versions 1.4 to 1.6)
        tts/                Online and offline narration (Version 1.7)
        background/         Tray service, background tasks, smart preload (Version 1.8)
    assets/
        icons/  images/  styles/
    data/  cache/  logs/    Empty placeholders; runtime data goes to user folders
    tests/                  pytest test suite
```

Dependency direction: `ui` may use every package. `core` uses no other
MediaHub package. The database package uses only `core` and SQLAlchemy.
Website-specific code stays in `source_manager/adapters`.

## Tests

```powershell
python -m pytest
```

The suite covers path management for the three operating system layouts,
configuration loading and repair, saving, logging setup, error types, the entry
point, database creation and initialization, sessions, schema versions,
migrations, every model, foreign keys, duplicate rules and persistence after
reopening. It also covers the theme engine: colour validation and conversion,
theme definitions and malformed theme data, the built-in themes, the exact
Pure Black Mode colours, WCAG luminance and contrast calculations, contrast
warnings, theme listing, lookup and switching, configuration integration and
persistence across restarts, missing theme fallback and user theme files.

## Development stages

| Stage | Content | Status |
| --- | --- | --- |
| 1.0-A | Project skeleton, paths, configuration, logging, errors | Done |
| 1.0-B | SQLite base: models, session, schema versions | Done |
| 1.0-C | Theme engine, semantic colours, default themes, Pure Black Mode | Done |
| 1.0-D | Colour palette generator and theme customizer logic | Planned |
| 1.0-E | Desktop shell, seven tabs, pages, Settings | Planned |
| 1.0-F | Theme Customizer interface | Planned |
| 1.0-G | System tray foundation | Planned |
| 1.0-H | Packaging and Version 1.0 handoff | Planned |

Later versions: personal library (1.1), discover and metadata (1.2), source
manager (1.3), manga reader (1.4), novel reader (1.5), video player (1.6),
text-to-speech (1.7), background services and smart preload (1.8), testing
(1.9), Windows release (2.0).

## Development rules

- Never bypass DRM, logins, CAPTCHAs or access controls of a source.
- Keep secrets and API keys out of the source code.
- Keep website-specific code in `app/source_manager/adapters`.
- Do not hard-code colours outside the theme package.
- Update this file and `requirements.txt` with every version.
