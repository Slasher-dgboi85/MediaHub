# MediaHub

MediaHub is a local-first Windows desktop application for discovering, watching
and reading anime, movies, TV series, manga, manhwa and novels in one place.
It is written in Python. The desktop interface will use PySide6, and personal
data is stored in SQLite.

> **Current status: Version 1.0-A — Project Foundation.**
> The application foundation is ready: paths, configuration, logging, error
> types and the package layout. **The graphical interface does not exist yet.**
> It is added in the following stages of Version 1.0.

## What works now

- `main.py` loads the configuration, prepares the user folders, starts the log
  file and prints a short status message.
- `app.core.paths` finds the application folders and the per-user folders for
  settings, data, cache and logs on Windows, Linux and macOS.
- `app.core.config` loads the JSON defaults, merges the user's `settings.json`,
  validates every value, repairs broken files with a backup, and saves changes
  atomically.
- `app.core.logging_setup` writes a rotating log file.
- `app.core.errors` holds the error types and the global exception hook.
- Empty package folders keep the planned module boundaries. They contain a
  short docstring only; they have no code yet.

## Requirements

- Windows 10 or 11 (64-bit)
- Python 3.11 or 3.12
- No third-party runtime package is needed for Version 1.0-A. Packages are
  added to `requirements.txt` in the version that first needs them.

## Install and run on Windows

Open **PowerShell** in the folder with `main.py`.

```powershell
# Create and activate a virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install test tools (runtime list is empty at this stage)
pip install -r requirements-dev.txt

# Start MediaHub
python main.py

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
| Database (from Version 1.0-B) | `%LOCALAPPDATA%\MediaHub\mediahub.db` |
| Logs | `%LOCALAPPDATA%\MediaHub\logs\mediahub.log` |
| Cache | `%LOCALAPPDATA%\MediaHub\cache` |

On Linux the folders are `~/.config/MediaHub`, `~/.local/share/MediaHub` and
`~/.cache/MediaHub`. On macOS they are under `~/Library/Application Support/MediaHub`
and `~/Library/Caches/MediaHub`.

Set the environment variable `MEDIAHUB_HOME` to put all user folders under one
custom folder. This is useful for a portable copy and for testing:

```powershell
$env:MEDIAHUB_HOME = "D:\MediaHubPortable"
python main.py
```

No absolute path is written in the code. All paths come from the user's home
folder, the environment or the location of `main.py`.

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

## Project structure

```text
MediaHub/
    main.py                 Entry point
    requirements.txt        Runtime dependencies (empty at this stage)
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
MediaHub package. Website-specific code stays in `source_manager/adapters`.

## Tests

```powershell
python -m pytest
```

The suite covers path management for the three operating system layouts,
configuration loading and repair, saving, logging setup, the error types and
the entry point. The tests use temporary folders and never touch your real
settings.

## Development stages

| Stage | Content | Status |
| --- | --- | --- |
| 1.0-A | Project skeleton, paths, configuration, logging, errors | Done |
| 1.0-B | SQLite base: models, session, schema versions | Planned |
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
