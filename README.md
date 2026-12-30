# MediaHub

MediaHub is a local-first Windows desktop application for discovering, watching
and reading anime, movies, TV series, manga, manhwa and novels in one place.
It is written in Python. The desktop interface will use PySide6, and personal
data is stored in a local SQLite database.

> **Current status: Version 1.0-B — Database Foundation.**
> Version 1.0-A (paths, configuration, logging, error types, package layout) is
> complete. Version 1.0-B adds the SQLite database layer with SQLAlchemy 2.x.
> **The graphical interface does not exist yet.** It is added in a later stage
> of Version 1.0.

## What works now

- `main.py` loads the configuration, prepares the user folders, starts the log
  file, creates or upgrades the database and prints a short status message.
  It supports `--check` and `--version`.
- `app.core.paths` finds the application folders and the per-user folders for
  settings, data, cache and logs on Windows, Linux and macOS.
- `app.core.config` loads the JSON defaults, merges the user's `settings.json`,
  validates every value, repairs broken files with a backup, and saves changes
  atomically.
- `app.core.logging_setup` writes a rotating log file.
- `app.core.errors` holds the error types and the global exception hook.
- `app.database` creates the SQLite database, manages sessions and stores the
  models listed under "Database" below.
- Empty package folders (`themes`, `ui`, `source_manager`, `media`, `tts`,
  `background`) keep the planned module boundaries. They have no code yet.

## Requirements

- Windows 10 or 11 (64-bit) for the desktop application
- Python 3.11 or 3.12
- SQLAlchemy 2.x (installed from `requirements.txt`)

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
| `appearance` | Selected theme name (the theme engine arrives in Version 1.0-C) |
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
        themes/             Theme engine and palettes (Versions 1.0-C, 1.0-D)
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
reopening.

## Development stages

| Stage | Content | Status |
| --- | --- | --- |
| 1.0-A | Project skeleton, paths, configuration, logging, errors | Done |
| 1.0-B | SQLite base: models, session, schema versions | Done |
| 1.0-C | Theme engine, semantic colours, default themes, Pure Black Mode | Planned |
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
