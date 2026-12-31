# MediaHub

MediaHub is a local-first Windows desktop application for discovering, watching
and reading anime, movies, TV series, manga, manhwa and novels in one place.
It is written in Python. The desktop interface uses PySide6, and personal
data is stored in a local SQLite database.

> **Current status: Version 1.0-G — System Tray Foundation.**
> Version 1.0-A (paths, configuration, logging, error types, package layout),
> Version 1.0-B (SQLite database layer with SQLAlchemy 2.x), Version 1.0-C
> (theme engine, semantic colour tokens, the Light, Dark and Pure Black Mode
> built-in themes, WCAG contrast warnings), Version 1.0-D (monochromatic
> palette generator and theme customizer backend), Version 1.0-E (desktop
> shell, seven navigation tabs, pages and Settings) and Version 1.0-F
> (graphical Theme Customizer) are complete.
> Version 1.0-G adds the system tray: a programmatically drawn MediaHub tray
> icon, a seven-entry tray context menu (Open, Resume Previous Session,
> Background Task Status, Pause/Resume Background Tasks, Settings, Exit),
> close and minimize behaviour that keeps MediaHub in the tray only while
> background tasks are active, tray notifications, tray controls in Settings
> -> General and the background task service foundation that later modules
> use. When the system tray is not available, MediaHub stays a normal desktop
> application and says so; it does not pretend to run in the tray.
> **Content is still empty in this version.** The pages show structure and
> meaningful empty states. External search, sources, playback, readers and
> TTS belong to later stages. No media task is invented: the background task
> service reports idle until a real worker registers a task.

## What works now

- `main.py` loads the configuration, prepares the user folders, starts the log
  file, creates or upgrades the database, loads the theme engine with the
  saved theme selection, applies the selected theme and opens the PySide6
  main window. It supports `--check` (no window, no display, no PySide6
  import) and `--version`.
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
  Pure Black Mode, user theme file loading and writing, `ThemeManager`, the
  monochromatic palette generator and `ThemeCustomizer`. See "Theme engine"
  and "Palette generator and theme customizer (Version 1.0-D)" below.
- `app.ui` is the desktop interface (Version 1.0-E): main window, sidebar
  with seven primary navigation tabs, header, the seven page structures,
  the Settings window with eleven sections, the central theme style sheet
  helper and the theme selection controls. See "Desktop shell, pages and
  Settings (Version 1.0-E)" below.
- `app.ui.customizer` is the Theme Customizer window (Version 1.0-F):
  colour wheel, HEX/RGB input, palette generator panel, semantic token
  editor, live preview, contrast panel and theme management. See "Theme
  Customizer interface (Version 1.0-F)" below.
- `app.background` is the background task service foundation (Version 1.0-G):
  `BackgroundTaskService`, `BackgroundTask` and `TaskStatus` with Qt signals,
  pause and resume, status text and thread-safe updates. See "System tray and
  background tasks (Version 1.0-G)" below.
- `app.ui.tray` is the system tray controller (Version 1.0-G): tray icon,
  context menu, notifications and status synchronisation. The tray icon is
  drawn in memory when no icon file exists in `assets/icons`.
- Empty package folders (`source_manager`, `media`, `tts`) keep the planned
  module boundaries. They have no code yet. `app.background` now contains the
  task service foundation; download, playback, reading and Smart Preload
  workers arrive in later stages.

## Requirements

- Windows 10 or 11 (64-bit) for the desktop application
- Python 3.11 or 3.12
- SQLAlchemy 2.x (installed from `requirements.txt`)
- PySide6 6.x, `PySide6>=6.6,<7.0` (installed from `requirements.txt`) for the
  desktop interface (Version 1.0-E)

The theme engine, the palette generator and the theme customizer use only the
Python standard library. Versions 1.0-C and 1.0-D add no new package; Version
1.0-E adds PySide6. Version 1.0-F adds the Theme Customizer interface and no
new package. Version 1.0-G adds the system tray and background task service
and no new package; the tray uses `QSystemTrayIcon` and `QMenu` from PySide6.

## Install and run on Windows

Open **PowerShell** in the folder with `main.py`.

```powershell
# Create and activate a virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install runtime and test packages
pip install -r requirements-dev.txt

# Start MediaHub (opens the desktop window; creates folders, settings, log
# and database on first start)
python main.py

# Start, check the setup and exit (no window and no display needed)
python main.py --check

# Print the version
python main.py --version

# Run all tests (GUI tests use the Qt offscreen platform when no display is set)
python -m pytest

# Run only the GUI tests with the offscreen platform explicitly
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest tests/test_ui_shell.py tests/test_ui_pages.py tests/test_ui_settings.py tests/test_ui_themes.py tests/test_ui_startup.py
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
| Custom theme files | `%APPDATA%\MediaHub\themes\<theme-id>.json` |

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
    storage.py       ThemeStore: read, save, update and delete user theme files
    manager.py       ThemeManager: load, list, select, switch, colours
    palette_generator.py  Monochromatic shades in the HSL colour space
    customizer.py    ThemeCustomizer: editing sessions, preview, contrast,
                     save, rename, duplicate, delete, import, export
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
  configuration folder. Version 1.0-C only read this folder. Version 1.0-D
  saves custom themes there through `ThemeStore` and `ThemeCustomizer`; see
  "Custom theme persistence" below. A bad file is skipped with a warning and
  never stops MediaHub. Identifiers of built-in themes and their aliases are
  reserved for built-in use.
- `ThemeManager.register_theme()` validates and adds one in-memory theme, for
  example a theme created by the palette generator or the theme customizer.
  Built-in identifiers and aliases cannot be registered; a theme cannot be
  marked as built-in by a user.
- `ThemeManager.unregister_theme()` removes a user theme from the in-memory
  list. Built-in themes and their aliases cannot be removed. The method does
  not touch theme files; use `ThemeCustomizer.delete_theme()` for saved custom
  themes.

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

## Palette generator and theme customizer (Version 1.0-D)

Version 1.0-D adds the backend for the future Theme Customizer page. It uses
only the Python standard library and does not need PySide6 or a display. The
existing 14 semantic tokens, the three built-in themes, Pure Black Mode and the
WCAG contrast checker are unchanged.

### What the palette generator does

The palette generator builds a monochromatic palette from one base colour in
the HSL colour space. HSL keeps hue, saturation and lightness apart, so all
shades keep the hue of the base colour. This is monochromatic harmony only; no
triadic, complementary or analogous harmony is implemented.

1. The base colour (HEX text or three RGB values) is converted to HSL.
2. The base saturation is multiplied by the `saturation` factor (0.0 to 2.0).
   0.0 gives neutral greys, 1.0 keeps the base saturation, values above 1.0
   add saturation up to full saturation.
3. `shade_count` lightness values are placed evenly between `min_lightness`
   and `max_lightness`. The shades are ordered from dark to light.
4. `brightness` (-1.0 to +1.0) moves every shade toward black or white.
5. Every shade is converted back to `#RRGGBB` in upper case.

The result is deterministic: the same base colour and settings always give
the same shades. The generated HEX values are rounded to 8-bit channels, so a
shade colour read back can differ from the floating-point HSL value by less
than one RGB step.

```python
from app.themes import (
    adjust_brightness,
    adjust_saturation,
    generate_palette,
    generate_shades,
    get_palette_preview_data,
    suggest_semantic_colors,
)

palette = generate_palette(
    "#1D4ED8",
    shade_count=9,          # 2 to 32, default 9
    min_lightness=0.06,     # default 0.06, must be below max_lightness
    max_lightness=0.96,     # default 0.96
    saturation=1.0,         # 0.0 to 2.0, default 1.0
    brightness=0.0,         # -1.0 to +1.0, default 0.0
)
palette.shades              # tuple of HEX colours, darkest first
palette.darkest, palette.lightest, palette.middle
palette.to_dict()           # plain data for logs, previews or JSON

generate_shades("#1D4ED8", shade_count=5)       # tuple with 5 HEX colours
generate_shades((29, 78, 216), shade_count=5)  # RGB input works too

adjust_saturation("#FF0000", 0.5)   # "#BF4040": less saturated, same hue/lightness
adjust_saturation("#FF0000", 0.0)   # "#808080": grey
adjust_saturation("#FF0000", 2.0)   # "#FF0000": clamped at full saturation
adjust_brightness("#808080", 0.5)   # "#C0C0C0": lighter
adjust_brightness("#808080", -0.5)  # "#404040": darker

swatches = get_palette_preview_data(palette)
# each entry: index, hex, rgb, hue, saturation, lightness, is_light, is_dark

mapping = suggest_semantic_colors(palette, appearance="dark")  # 14 tokens
```

- `Palette` is a read-only object with `base_color`, `shades`, `shade_count`,
  `darkest`, `lightest`, `middle`, `min_lightness`, `max_lightness`,
  `saturation`, `brightness` and `to_dict()`. It supports `len()`, iteration
  and indexing.
- `color_to_hsl()` and `hsl_to_hex()` expose the HSL conversion. Hue is in
  degrees; saturation and lightness are from 0.0 to 1.0.
- `get_palette_preview_data()` accepts a `Palette` or a base colour with the
  `generate_palette()` settings. `suggest_semantic_colors()` maps the shades
  to all 14 tokens in the stable token order. `appearance` is `"dark"`,
  `"light"` or `"auto"`; with `"auto"` the appearance is dark when the base
  colour has a lightness below 0.5 and light otherwise. The mapping uses
  fixed shade positions, so any shade count works.
- `normalize_color()` in `app.themes.colors` turns HEX or RGB input into
  `#RRGGBB`. `hex_to_rgb()`, `rgb_to_hex()`, `parse_color()` and the other
  Version 1.0-C colour functions are unchanged.
- Invalid colours raise `ColorError`. Invalid palette settings raise
  `PaletteError`, which is both a `ThemeError` and a `ValueError`, with a
  readable message such as "The shade count must be from 2 to 32." Background
  colours, CSS colour names, alpha channels and palette settings outside the
  ranges above are refused. No value is corrected silently.

### ThemeCustomizer API

`ThemeCustomizer` holds one editing session. Create several customizer
objects to edit several themes side by side; sessions share only the
`ThemeManager` and the `ThemeStore`. Unsaved changes live only in the
customizer object. `ThemeManager`, the `theme` selection in `settings.json`
and the theme files do not change until `save_theme()` is called.

```python
from app.themes import ThemeCustomizer

customizer = ThemeCustomizer(themes)   # themes: a loaded ThemeManager
```

The constructor accepts `manager` (optional `ThemeManager`), `theme_store`
(optional `ThemeStore`; the manager's store is used when it is not given) and
`clock` (optional function that returns a `datetime`; tests inject a fixed
clock for the metadata timestamps). Without a manager and without a store,
themes can be edited in memory but cannot be saved.

| Method | Purpose |
| --- | --- |
| `start_new_theme(*, theme_id=None, name=None, description=None, template=None, base_color=None)` | Start a new unsaved custom theme. With `template` (a `Theme`, a built-in id, a legacy alias or a custom theme id) the colours, description and default name come from that theme. Without a template a monochromatic palette is generated from `base_color` (default `#1D4ED8`, dark appearance). If `theme_id` is omitted an unused id such as `custom-theme`, `dark-custom` or `pure-black-custom` is chosen. |
| `load_for_editing(theme_id)` | Load a theme into the session. A built-in theme starts a new custom copy with a new id (for example `pure-black-custom`) and `template_id`; the built-in original is never edited. A custom theme is edited in place, keeps its metadata and timestamps, and stays unchanged on disk until `save_theme()`. |
| `set_base_color(color)` | Store a base colour (HEX or RGB) for palette generation. Returns `#RRGGBB`. It does not change theme colours. |
| `generate_palette(*, shade_count=9, min_lightness=0.06, max_lightness=0.96, saturation=1.0, brightness=0.0)` | Generate and store a palette from the base colour. Returns the `Palette`. It does not change theme colours. |
| `apply_palette(palette=None, *, mapping=None, appearance="auto")` | Assign palette shades to tokens with `suggest_semantic_colors()` or with an explicit token-to-colour `mapping`. Returns all 14 current colours. |
| `set_token(token, color)` | Change one semantic colour (HEX or RGB). Returns `#RRGGBB`. The preview updates at once. |
| `set_tokens(mapping)` | Change several colours. All entries are validated first, so an error changes nothing. Returns all 14 current colours. |
| `set_token_channel(token, channel, value)` | Change one RGB channel (`"red"`, `"green"`, `"blue"` or 0, 1, 2; value 0-255) and return the new HEX colour. |
| `get_token(token)`, `get_token_rgb(token)` | Read one current colour as HEX or as `(red, green, blue)`. |
| `set_name(name)`, `set_description(text)` | Change the display name (1-80 characters) or description (up to 500 characters). Invalid values leave the old value. |
| `set_theme_id(theme_id)` | Change the id of a new, unsaved theme. Saved themes keep their id while edited; use `rename_theme()` for a saved theme. |
| `reset_token(token)` | Reset one colour to the template colour of the session. |
| `reset_theme()` | Reset colours, name, description, base colour and palette to the state in which the session started (the template snapshot). |
| `cancel_editing()` | Close the session and discard all unsaved changes. Saved themes stay as they are. |
| `get_current_theme()` | Return the current validated, immutable `Theme` for the session, saved or not. |
| `get_preview_data()` | Return a `ThemePreview` for the unsaved state. |
| `get_contrast_report(*, threshold=4.5)` | Return the WCAG `ContrastReport` for the unsaved colours. |
| `save_theme()` | Save a new theme or update the edited custom theme in the user theme folder. Returns the saved `Theme`. |
| `rename_theme(theme_id, new_name, *, new_id=None)` | Rename a saved custom theme and optionally change its identifier. |
| `duplicate_theme(theme_id, *, new_id=None, new_name=None)` | Save a copy of any theme (built-in or custom) as a new custom theme. |
| `delete_theme(theme_id)` | Delete a saved custom theme file. Built-in themes are refused. |
| `list_custom_themes()` | Return the saved custom themes sorted by name and id. |
| `load_custom_theme(theme_id)` | Return one saved custom theme. |
| `import_theme(source, *, new_id=None, new_name=None, overwrite=False)` | Validate and save a theme from a JSON file or a mapping. |
| `export_theme(theme_id, destination, *, overwrite=False)` | Write any theme as a JSON file and return the written path. |

Properties: `manager`, `theme_store`, `is_editing`, `theme_id`, `name`,
`description`, `template_id`, `base_color`, `palette`, `has_unsaved_changes`
and `contrast_warnings`. Errors that depend on the session state raise
`ThemeCustomizerError`; all customizer errors are `ThemeError` subclasses.

#### Preview data

`get_preview_data()` builds a new `ThemePreview` on every call, so it always
shows the current unsaved state. It works before any save and never changes a
colour. The preview contains:

- `colors`: all 14 semantic tokens as token name to `#RRGGBB` (read-only).
- `rgb`: the same tokens as `(red, green, blue)`.
- `regions`: ready-to-use colours for common interface parts: `background`,
  `sidebar`, `surface`, `surface_hover`, `card` and `panel` (both the surface
  colour), `button` and `button_background` (the button colour), `button_text`,
  `text_primary`, `text_secondary`, `border`, `primary`, `secondary`,
  `success`, `warning` and `error`.
- `contrast` (the `ContrastReport`) and `warnings` (the readable contrast
  warnings), `has_unsaved_changes`, `is_new`, `base_color`, `palette` and
  `template_id`.
- `to_dict()` returns plain JSON-compatible data, including every checked
  contrast pair.

#### Built-in theme protection

Light, Dark and Pure Black Mode are protected in every operation:

- `load_for_editing()` on a built-in theme starts a custom copy with a
  different id and `built_in=False`. The original object, its id and its
  colours never change.
- `start_new_theme(theme_id=...)` refuses `light`, `dark`, `pure-black`,
  `default-light` and `default-dark` with `ProtectedThemeError`.
- `set_theme_id()`, `rename_theme()`, `duplicate_theme(new_id=...)` and
  `import_theme()` refuse reserved identifiers with `ProtectedThemeError`.
- `delete_theme()`, `rename_theme()` and `duplicate_theme()` cannot change a
  built-in theme. `ThemeStore.save_theme()` refuses a theme that is marked
  `built_in=True` or uses a reserved identifier.
- The pure black colours stay exactly `#000000` for `background`, `sidebar`
  and `surface`, `#1A1A1A` for `surface_hover`, `#FFFFFF` for `text_primary`,
  `primary` and `button`, `#B3B3B3` for `text_secondary` and `secondary`,
  `#000000` for `button_text`, `#333333` for `border`, `#4ADE80` for `success`,
  `#FBBF24` for `warning` and `#F87171` for `error`.

#### Contrast and accessibility

Every preview and `get_contrast_report()` call runs the existing WCAG 2.x
checker on the current colours: 21 foreground/background pairs, WCAG AA normal
text target 4.5:1 by default. Failing pairs list the foreground and background
token names in readable warnings, for example:

```text
Theme 'ocean': text_primary on background has contrast 1.00:1, below 4.5:1 (WCAG AA normal text).
```

Low contrast never blocks editing. Colours that the user selects are kept
exactly as chosen; they are never changed silently. `threshold` can be passed
to `get_contrast_report()` for a stricter or looser check; a threshold of 0 or
less raises `ValueError`. Correct contrast pairs do not produce warnings.

### Custom theme persistence

Saved custom themes are JSON files in the existing user theme folder:

- Windows: `%APPDATA%\MediaHub\themes\<theme-id>.json`
- Linux: `~/.config/MediaHub/themes/<theme-id>.json`
- macOS: `~/Library/Application Support/MediaHub/themes/<theme-id>.json`
- Portable mode and tests: `<MEDIAHUB_HOME>/config/themes/<theme-id>.json`

The format version stays `1`, and `Theme.to_dict()` keeps unknown metadata
fields. Version 1.0-D adds these metadata fields to saved custom themes:

| Field | Meaning |
| --- | --- |
| `created_at` | ISO 8601 UTC time when the theme was first saved or created in the session |
| `modified_at` | ISO 8601 UTC time of the last save |
| `template_id` | Identifier of the theme used as template or source, when there is one |

`built_in` is `false` for every custom theme (the user-created status).
Unknown fields from a file (for example `author`) are kept in `metadata` and
written back. `Theme` objects and built-in theme files do not change.

Safety rules of `ThemeStore` and `ThemeCustomizer`:

- A new custom theme never replaces an existing file unless `overwrite=True`
  is passed to the low-level store or import call. `save_theme()` for a new
  session is an insert; an existing custom theme is updated only through its
  own editing session or an explicit `overwrite=True` import.
- Theme ids are lowercase letters, numbers, `-` and `_`, start with a letter
  or number and have at most 64 characters. Duplicate ids are refused
  (`ThemeExistsError`); duplicate display names are allowed.
- Files are written atomically: JSON goes to `<name>.json.tmp` and then
  replaces the target in one step. A failed write removes the temporary file,
  keeps the old target file unchanged and raises `ThemeStorageError` with the
  reason (for example a permission error).
- A failed save leaves the editing session and the old file as they were.
- `rename_theme()` with a new id writes the new file and then removes the old
  file. If removing the old file fails, the new file is removed again and
  `ThemeStorageError` is raised.
- `delete_theme()` and `rename_theme()` refuse missing custom themes
  (`ThemeNotFoundError`) and built-in themes (`ProtectedThemeError`).
- When an older Version 1.0-C file has a different file name (for example
  `my-blue.json` with `"id": "ocean"`), the store finds it by the identifier
  in the file. Saving or renaming the theme writes the standard
  `<id>.json` file and removes the old file, so the theme is not loaded twice.
- Version 1.0-C files without `created_at`, `modified_at` and `template_id`
  still load. When they are saved, the missing timestamps are added and
  unknown fields are kept. The Version 1.0-C loading tests still pass.
- A deleted theme that is open in an editing session turns that session into
  a new, unsaved theme with the same colours, so work is not lost silently.
- `ThemeManager` is updated after save, rename, duplicate, import and delete
  when the customizer and the manager use the same theme folder (the normal
  setup).

Errors: `ThemeStorageError` (read, write, delete or JSON problems),
`ThemeNotFoundError`, `ThemeExistsError` and `ProtectedThemeError` are all
subclasses of `ThemeError`.

### Import and export

`export_theme(theme_id, destination)` writes the theme in the same JSON format
as a theme file:

```json
{
  "format_version": 1,
  "id": "ocean",
  "name": "Ocean",
  "description": "My blue theme",
  "category": "custom",
  "built_in": false,
  "colors": {
    "background": "#040A1B",
    "sidebar": "#0A1C4E",
    "surface": "#112E80",
    "surface_hover": "#1841B3",
    "primary": "#60A5FA",
    "secondary": "#88A3EF",
    "button": "#557CE8",
    "button_text": "#040A1B",
    "border": "#3B5BBF",
    "text_primary": "#EDF1FD",
    "text_secondary": "#88A3EF",
    "success": "#88A3EF",
    "warning": "#BACAF6",
    "error": "#88A3EF"
  },
  "created_at": "2026-01-02T03:04:05+00:00",
  "modified_at": "2026-01-02T03:04:05+00:00"
}
```

- All 14 colour tokens, `format_version`, `id`, `name`, `description`,
  `category` and `built_in` are required (the reader accepts omitted
  `description`, `category`, `built_in` and `format_version` as before).
  Unknown top-level fields are kept.
- `destination` is a file path, or an existing folder where
  `<theme-id>.json` is written. Parent folders are created. An existing file
  is replaced only with `overwrite=True` (`ThemeExistsError` otherwise).
- `import_theme(source, new_id=None, new_name=None, overwrite=False)` accepts a
  JSON file path or a mapping. It validates the data with the same rules as
  every theme, preserves unknown metadata and the original `created_at`, and
  sets `modified_at` to now. It refuses built-in-flagged themes and reserved
  ids (`ProtectedThemeError`), refuses an existing id unless `overwrite=True`
  (`ThemeExistsError`), and reports missing files, permission errors and bad
  JSON as `ThemeStorageError`.
- Built-in themes can be exported for backup or reference. Their export keeps
  `"built_in": true`, and `import_theme()` refuses such a file. Use
  `duplicate_theme()` to start a custom theme from a built-in one.
- Duplicate display names are allowed on import.

### Example: create, preview, check and save a custom theme

```python
from app.core.config import ConfigManager
from app.core.paths import AppPaths
from app.themes import ThemeCustomizer, ThemeManager

config = ConfigManager(AppPaths.default())
config.load()
themes = ThemeManager(config)
themes.load_themes()

customizer = ThemeCustomizer(themes)

# 1. Start a new custom theme (unsaved).
customizer.start_new_theme(theme_id="ocean", name="Ocean", description="My blue theme")

# 2. Select a base colour (HEX or RGB).
customizer.set_base_color("#1D4ED8")          # or (29, 78, 216)

# 3. Generate a monochromatic palette.
palette = customizer.generate_palette(
    shade_count=9,
    min_lightness=0.06,
    max_lightness=0.96,
    saturation=0.85,
    brightness=0.0,
)

# 4. Assign the generated shades to the semantic tokens.
customizer.apply_palette(palette, appearance="dark")
customizer.set_token("primary", "#60A5FA")         # optional single change
customizer.set_token_channel("border", "blue", 191)  # optional RGB channel change

# 5. Get preview data for the unsaved theme (all 14 tokens and regions).
preview = customizer.get_preview_data()
print(preview.name, preview.colors["background"], preview.regions["surface"])

# 6. Get contrast warnings for the unsaved colours.
report = customizer.get_contrast_report()
for warning in report.warnings:
    print(warning)

# 7. Save the theme to <config folder>/themes/ocean.json.
saved = customizer.save_theme()
print(saved.id, saved.metadata["created_at"], saved.metadata["modified_at"])
```

More examples:

```python
# Start from a protected built-in theme.  The original never changes.
copy_customizer = ThemeCustomizer(themes)
copy_customizer.load_for_editing("pure-black")   # id: pure-black-custom
copy_customizer.set_token("primary", "#93C5FD")
copy_customizer.save_theme()

# Duplicate, rename, export, import and delete saved custom themes.
ocean_copy = customizer.duplicate_theme("ocean", new_id="ocean-light", new_name="Ocean Light")
customizer.rename_theme("ocean-light", "Ocean Sky", new_id="ocean-sky")
export_path = customizer.export_theme("ocean-sky", "D:/Backups/ocean-sky.json")
customizer.import_theme(export_path, new_id="ocean-restored")
customizer.delete_theme("ocean-restored")

# Choose a saved custom theme as the active theme (stored in settings.json).
themes.set_active_theme("ocean")
```

### Known limitations of Version 1.0-D

- There is no Theme Customizer window in Version 1.0-D: no colour wheel and
  no customizer page in Settings. The backend returns ready preview data and
  colour mappings that Version 1.0-F uses. The general theme style sheet
  helper from Version 1.0-E is in `app/ui/theme_application.py`.
- Version 1.0-F (done) adds the Theme Customizer window that uses this
  backend.
- Only monochromatic palettes are generated. Triadic, complementary and
  analogous harmonies and Adobe Color integration are not part of this
  version.
- The palette generator works in HSL with 8-bit sRGB output. It does not
  manage display colour profiles or wide-gamut colours, and alpha
  transparency is not supported.
- Custom themes live in `themes/*.json`. There is no theme bundle, archive
  import or cloud sync; one file contains one theme.
- Timestamps are ISO 8601 UTC text and use the system clock; they are not a
  security or audit feature.
- `rename_theme()` uses two file operations when the id changes. A crash
  between saving the new file and removing the old file can leave the old
  file; the next load reports the duplicate theme with a warning.
- `ThemeManager` and the customizer must point to the same theme folder for
  automatic manager refresh through `load_themes()`. With different folders,
  the manager is updated in memory only.
- When a saved theme is open in an editing session with unsaved changes,
  `rename_theme()` refuses to run. Finish or cancel the session first.
- The example file content in this README is illustrative; colours change
  with the chosen base colour and settings.

### Theme tests

```powershell
python -m pytest tests/test_themes.py tests/test_theme_contrast.py tests/test_theme_manager.py tests/test_palette_generator.py tests/test_theme_customizer.py tests/test_theme_persistence.py
```

Version 1.0-D adds 186 tests: palette and HSL behaviour, customizer editing,
RGB channel editing, resets, cancellation, preview data, contrast warnings,
built-in protection, save and update, rename, duplicate, delete, import,
export, permission and write failures, duplicate ids and names, persistence
after restart, and Version 1.0-C file compatibility. All tests use temporary
folders, temporary configurations and a fixed test clock; they never touch
the real user settings, database or theme folder.

### Deferred to later stages

- Version 1.0-E (done): desktop shell, seven main tabs, pages and Settings.
- Version 1.0-F (done): Theme Customizer interface with the colour wheel,
  live preview widgets, saving, importing and exporting through the backend
  from this version, opened from Settings -> Appearance -> Customize Theme.
- Version 1.0-G: system tray foundation.
- Version 1.0-H: packaging and the Version 1.0 handoff.

## Desktop shell, pages and Settings (Version 1.0-E)

Version 1.0-E adds the first graphical MediaHub interface with PySide6. The
application now starts into a real desktop window. All pages show structure
and meaningful empty states; no media data is invented and no source is
contacted.

### How to launch MediaHub

```powershell
python main.py            # opens the desktop window
python main.py --check    # checks the setup and exits, no window, no display
python main.py --version  # prints the version and exits
```

`--check` never imports PySide6 and never creates a `QApplication`, so it
works on a server or in a terminal without a display. When PySide6 is not
installed, normal startup prints a readable message that tells you to run
`pip install -r requirements.txt` and exits with code 1. The database is also
closed cleanly in that case.

### Desktop architecture

```text
app/ui/
    __init__.py            Public exports
    main_window.py         MainWindow: sidebar, header, stacked pages, shortcuts
    navigation.py          PRIMARY_NAV_ITEMS and the sidebar widgets
    theme_application.py   build_stylesheet() and ThemeApplication (QSS from tokens)
    pages/
        base.py            BasePage, PageHeader, SectionCard, ChipBar,
                           SearchEntry, GenrePlaceholder, ResultsArea, NoticeBanner
        home_page.py       HomePage
        discover_page.py   DiscoverPage
        anime_page.py      AnimePage
        movie_page.py      MoviePage
        tv_series_page.py  TvSeriesPage
        manga_page.py      MangaPage
        novels_page.py     NovelsPage
    settings/
        __init__.py
        settings_window.py       SettingsWindow with eleven sections
        settings_navigation.py   category list and section ids/labels
        pages/
            base.py                  SettingsPage and PlaceholderSettingsPage
            general_page.py          GeneralPage
            appearance_page.py       AppearancePage
            sources_page.py          SourcesPage
            playback_page.py         PlaybackPage
            reading_page.py          ReadingPage
            tts_page.py              TtsPage
            smart_preload_page.py    SmartPreloadPage
            background_page.py       BackgroundPage
            storage_page.py          StoragePage
            library_page.py          LibraryPage
            advanced_page.py         AdvancedPage
```

- `MainWindow` reads its size (`window.width`, `window.height`), minimum size
  (`window.min_width`, `window.min_height`) and `window.start_maximized` from
  the loaded configuration. The window is resizable and the pages scroll when
  the window is small. An application icon from `assets/icons` is used when an
  icon file exists (no icon file is bundled yet).
- The header shows the current page title, a disabled search placeholder, a
  Settings button and an empty slot for future profile/status controls.
- The sidebar shows the MediaHub brand, the seven navigation items and a
  Settings button at the bottom. `Alt+1` to `Alt+7` switch pages and `Ctrl+,`
  opens Settings.
- When `startup.restore_last_page` is true, the last open page is restored at
  startup and saved again when the window closes. When
  `general.confirm_on_exit` is true, closing the window asks for confirmation.
- Normal startup prepares paths, loads `ConfigManager`, initializes the
database, loads `ThemeManager`, creates the `QApplication`, applies the active
theme style sheet, shows `MainWindow` and runs the Qt event loop. The database
is closed in a `finally` block after the event loop ends or a startup error
occurs.

### Seven primary navigation tabs

MediaHub has exactly seven primary navigation items, in this order:

| # | Label | Page identifier | Page class |
| --- | --- | --- | --- |
| 1 | Home | `home` | `HomePage` |
| 2 | Discover | `discover` | `DiscoverPage` |
| 3 | Anime | `anime` | `AnimePage` |
| 4 | Movie | `movie` | `MoviePage` |
| 5 | TV Series | `tv-series` | `TvSeriesPage` |
| 6 | Manga / Manhwa | `manga` | `MangaPage` |
| 7 | Novels | `novels` | `NovelsPage` |

The labels come from `app.ui.navigation.PRIMARY_NAV_ITEMS` and are used
unchanged in the sidebar, the header and the window title (`MediaHub - Home`).
The selected item has a distinct checked state. Settings is **not** an eighth
navigation item: Settings and Source Manager are no primary tabs. Settings
opens in its own window.

### Pages and what is a placeholder

| Page | Implemented in 1.0-E | Placeholders (clearly marked) |
| --- | --- | --- |
| Home | 15 section cards with meaningful empty states: Continue Watching / Reading, Recently Watched / Read, Watchlist / Reading List, Favourites, Most Watched Today / This Week / This Month, Trending Anime / Movies / TV Series / Manga / Manhwa / Novels, Recently Added, Upcoming Releases, Background Task Status | All content (no library or statistics data yet) |
| Discover | Search field layout, content category list, genre area, results area with empty search state | Search field and Search button are disabled; category, year, language, rating, popularity, ongoing/completed and source controls are disabled and marked as planned |
| Anime | Section chips: All Anime, Latest, Most Popular, Highest Rated, Recently Updated, Ongoing, Completed. Selecting a chip updates the results empty state | Search and listings |
| Movie | Section chips: All Movies, Latest, Most Popular, Highest Rated, Recently Added; genre area | Search, genres and listings |
| TV Series | Section chips: All Series, Latest, Most Popular, Highest Rated, Recently Updated, Ongoing, Completed; genre area | Search, genres and listings |
| Manga / Manhwa | Section chips: All, Latest, Most Popular, Highest Rated, Recently Updated, Ongoing, Completed; genre area; note about the future reader | Search, genres, listings and the reader |
| Novels | Section chips: All Novels, Latest, Most Popular, Highest Rated, Recently Updated, Ongoing, Completed; genre area; note about the future reader and narration | Search, genres, listings, the reader and TTS |

Empty states never contain invented titles, ratings or popularity values. The
section chips are working controls: they change the selected section and the
empty-state text. Disabled controls have a tooltip and a visible note that the
function arrives in a later version.

### Settings window

Settings opens from the sidebar button, the header button or `Ctrl+,` and is
docked as a separate non-modal window (`MediaHub - Settings`) with a category
list on the left and one page per section on the right. The eleven sections
are:

1. **General** - application language (English in this version, others
   planned), confirm on exit, restore last page, last saved page. Starting at
   login and starting minimized to the tray are shown disabled.
2. **Appearance** - active theme display, a clearly visible **Customize Theme...**
   button that opens the Theme Customizer (Version 1.0-F), Light, Dark and
   Pure Black Mode radio buttons, a Custom themes list with one radio button
   per saved custom theme, and the WCAG contrast summary.
3. **Sources** - explanation that Source Manager is planned for a later stage;
   planned options are disabled.
4. **Playback** - planned video player preferences, disabled.
5. **Reading** - planned manga/novel reader preferences, disabled.
6. **TTS** - planned narration preferences, disabled.
7. **Smart Preload** - planned preload preferences, disabled.
8. **Background** - planned tray and background preferences, disabled.
9. **Storage** - read-only Configuration, Data, Cache, Logs and Database
   locations taken from `AppPaths` (and `MEDIAHUB_HOME` when set).
10. **Library** - planned library preferences, disabled.
11. **Advanced** - application version, package version, development stage,
    Python, PySide6 and Qt versions, Qt platform, database schema version,
    settings file and database file. No credentials or secrets are shown.

Every section has its own page widget. Planned options are disabled check
boxes with a "planned for a later version" status line; they do not pretend to
work.

### ConfigManager integration

- Settings pages load current values from `ConfigManager.config` and save one
  change at a time with `ConfigManager.save()` after replacing only the
  affected field. Unknown options in the user file stay ignored, and unrelated
  settings are not overwritten.
- General saves `general.language`, `general.confirm_on_exit` and
  `startup.restore_last_page`. Appearance saves `appearance.theme` through
  `ThemeManager` (see below).
- A failed save shows "Could not save settings: ..." below the page content in
  the error colour, and the control returns to the saved value.
- No second settings system and no new configuration schema were introduced.

### ThemeManager integration

- `ThemeApplication` (in `app/ui/theme_application.py`) builds the Qt style
  sheet from the 14 semantic colour tokens of the active theme with
  `build_stylesheet()`. All 14 tokens are used in the style sheet. Page and
  settings modules contain no colour values; a test scans them for HEX
  colours.
- `ThemeApplication.set_theme(theme_id)` calls
  `ThemeManager.set_active_theme(theme_id)`, which validates the theme and
  saves the selection in `settings.json`. Then the style sheet is applied to
  the running `QApplication`, so the visible interface changes at once. A
  `theme_changed` signal reports the new theme identifier.
- Light, Dark and Pure Black Mode all apply. Pure Black Mode keeps its exact
  colours (`#000000` background, sidebar and surface, `#FFFFFF` main text,
  `#B3B3B3` secondary text, `#333333` borders). Switching away from it does
  not change any theme file.
- The selected theme persists after restart through the existing
  configuration. A custom theme selected in 1.0-D stays selected and is shown
  as the active theme (no built-in radio button is checked then).
- The palette generator, the customizer backend and the theme definitions are
  unchanged.

### Working features and placeholders

Working in Version 1.0-E (still working in Version 1.0-F):

- Launching the desktop window and closing it cleanly.
- Seven primary navigation tabs with working page switching and shortcuts.
- Sidebar Settings access and the separate Settings window with 11 sections.
- Section chips on Anime, Movie, TV Series, Manga / Manhwa and Novels that
  change the selected section and the empty-state text.
- General, startup and appearance settings saved through `ConfigManager`.
- Light, Dark and Pure Black Mode switching through `ThemeManager`, with
  immediate restyling and persistence.
- Storage and Advanced information pages.
- `--version` and `--check` (no Qt, no display).

Version 1.0-F adds:

- The Theme Customizer window with the colour wheel, HEX/RGB input, palette
  generator, semantic colour editor, live preview, contrast panel and theme
  management (see the Version 1.0-F section below).
- Custom themes in the Appearance theme selection and immediate application of
  saved custom themes through `ThemeApplication`.

Placeholders (not functional yet, shown disabled or as information):

- All media content, search, filters, genres and result lists.
- Source Manager, playback, reading, TTS, Smart Preload, tray/background and
  library management.
- Header search and header profile/status controls (only empty slots).

### GUI tests

GUI tests run with the Qt offscreen platform and need no physical display.
`tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen` with `setdefault` when no
platform is chosen, so `python -m pytest` works on a desktop too. To run the
offscreen GUI tests explicitly:

```powershell
# Windows PowerShell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest tests/test_ui_shell.py tests/test_ui_pages.py tests/test_ui_settings.py tests/test_ui_themes.py tests/test_ui_startup.py tests/test_ui_customizer_widgets.py tests/test_ui_customizer_window.py
```

```bash
# Linux and macOS
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_ui_shell.py tests/test_ui_pages.py tests/test_ui_settings.py tests/test_ui_themes.py tests/test_ui_startup.py tests/test_ui_customizer_widgets.py tests/test_ui_customizer_window.py
```

On Linux, PySide6 needs the usual desktop libraries (`libGL`, `libEGL`,
`libxkbcommon`, `libxcb` and fonts) even for the offscreen platform. On
Windows these libraries are part of the system or bundled with the PySide6
wheel.

Version 1.0-E adds 152 tests: 34 for the main window and navigation, 21 for
the page structures, 45 for Settings, 16 for theme integration and style
sheet rules, 7 for startup and shutdown, and 29 import checks for the new UI
modules.

### Known limitations of Version 1.0-E

- Pages show structure and empty states only. There is no content retrieval,
  database integration for pages, playback, reader, TTS, tray or Source
  Manager in this version.
- Search fields, category and genre filters are disabled placeholders. They
  are deliberately not functional so they cannot look like working search.
- The window size and the last page are saved. Free-form window geometry
  (position and size after resizing) is not saved yet because the existing
  configuration schema has no fields for it; `window.remember_geometry` is
  kept for a later stage.
- `startup.launch_at_login` and `startup.start_minimized_to_tray` are shown
  disabled in Settings; the system tray arrives in Version 1.0-G.
- Application language is English only. The language value is saved through
  the existing configuration, but no translations exist yet.
- No icon file is bundled, so the window uses the default Qt icon. Icon files
  placed in `assets/icons/mediahub.png`, `mediahub.ico` or `mediahub.svg` are
  used automatically.
- The interface was tested with the Qt offscreen platform on Linux (Xvfb-free
  headless run). It was not viewed on a physical screen and not run on
  Windows. Look, font sizes and spacing on Windows are not visually verified.
- Version 1.0-E was built and tested with PySide6 6.12.1 on Linux.

### Deferred to later stages

- Version 1.0-F (done): Theme Customizer interface (colour wheel, live
  preview, save/import/export), opened from Appearance Settings.
- Version 1.0-G: system tray foundation.
- Later stages: Discover backend, Source Manager, readers, video player, TTS,
  Smart Preload, background services, Windows packaging.

## Theme Customizer interface (Version 1.0-F)

Version 1.0-F turns the theme customizer backend of Version 1.0-D into a
complete graphical interface. It uses the existing `ThemeCustomizer`,
`ThemeManager`, `ThemeStore`, palette generator, contrast functions,
`ThemeApplication` and `ConfigManager`. No second theme system and no new
configuration schema were added.

### How to open the Theme Customizer

1. Start MediaHub (`python main.py`).
2. Open **Settings** (sidebar button, header button or `Ctrl+,`).
3. Select **Appearance** and press **Customize Theme...**.

The Theme Customizer opens as a separate, non-modal window
(`MediaHub - Theme Customizer`). It is resizable and has three scrollable
columns:

- **Left**: theme selection and management, the colour wheel with base
  colour input and the monochromatic palette generator.
- **Middle**: the semantic colour editor for all 14 tokens.
- **Right**: the live preview and the accessibility/contrast panel.

Opening the customizer loads the active theme. A custom theme is edited in
place. A built-in theme (Light, Dark or Pure Black Mode) is read-only and
opens as a new custom copy with an unused id such as `dark-custom`; the
built-in colours never change.

### Modules

```text
app/ui/customizer/
    __init__.py            Public exports
    color_wheel.py         ColorWheel: interactive hue/saturation wheel
    color_inputs.py        ColorInputs (HEX, RGB, preview) and ColorSwatchButton
    palette_panel.py       PalettePanel: palette generator controls and shades
    token_editor.py        TOKEN_LABELS, TokenRow and TokenEditor (14 tokens)
    preview.py             ThemePreviewPanel: live preview of the unsaved theme
    contrast_panel.py      ContrastPanel: WCAG ratios, AA/AAA status, warnings
    customizer_window.py   ThemeCustomizerWindow: layout and theme management
```

`app/ui/theme_application.py` was extended with the customizer style sheet
rules, `build_preview_stylesheet()`, `apply_widget_stylesheet()` and the
painting helpers (`paint_color_wheel()`, `paint_swatch()`, `swatch_pixmap()`,
`swatch_icon()`, `qcolor_from_hex()`, `hsv_hex()`, `hue_saturation()`). All
colour values and `QColor`/`setStyleSheet` calls stay in that module; the
customizer modules contain no colour values.

### Colour wheel and base colour

- `ColorWheel` is a real Qt widget drawn with `QPainter` (a conical hue
gradient and a radial saturation gradient). Hue follows the angle around the
wheel; saturation follows the distance from the centre.
- Click and drag with the left mouse button select a colour. Clicks outside
the circle and other mouse buttons are ignored safely. The selected colour is
shown by a marker on the wheel.
- The selected colour is shown as HEX text and as R, G and B values. Users
  can type a HEX value (`#RGB` or `#RRGGBB`, any case) or change the R, G and
  B spin boxes (0 to 255).
- Invalid HEX text (for example `nope` or `#12`) shows a readable message and
  does not change the current colour. RGB values outside 0 to 255 are
  rejected by `ColorInputs.submit_rgb()` with a readable message and by the
  spin box range.
- The colour to edit is chosen in **Colour to edit**: the **Base colour**
  (used for palette generation) or one of the 14 semantic tokens. Choosing a
  base colour calls `ThemeCustomizer.set_base_color()` at once. It does not
  change theme colours until a palette or token is applied.
- Each token row has a **Pick** button that loads that token colour into the
  wheel, so the wheel then edits that token directly.

### Monochromatic palette generator

The palette panel uses the existing palette generator through
`ThemeCustomizer.generate_palette()` and keeps its validation and ranges:

| Control | Range | Default |
| --- | --- | --- |
| Number of shades | 2 to 32 | 9 |
| Minimum lightness | 0.00 to 1.00 | 0.06 |
| Maximum lightness | 0.00 to 1.00 (must be higher than the minimum) | 0.96 |
| Saturation | 0.00 to 2.00 | 1.00 |
| Brightness | -1.00 to 1.00 | 0.00 |

- **Generate Palette** creates the shades and shows them as clickable colour
  swatches from dark to light. An invalid setting (for example minimum
  lightness above maximum lightness) shows the `PaletteError` message and
  keeps the old shades.
- Click a shade to select it, choose a token in **Apply to** and press
  **Apply Selected Shade** to call `ThemeCustomizer.set_token()`. With **All
  tokens (automatic mapping)** selected, the complete palette is mapped with
  the existing `suggest_semantic_colors()` mapping and the chosen appearance
  (Automatic, Dark or Light mapping).
- **Apply Full Palette** always maps all shades to the 14 tokens.

### Semantic colour editor

The middle column shows all 14 semantic tokens (background, sidebar, surface,
surface_hover, primary, secondary, button, button_text, border, text_primary,
text_secondary, success, warning, error). Each row shows the human-readable
label, the token name, a colour swatch, the RGB values, a HEX field, a
**Pick** button and a **Reset** button.

- A valid HEX value in a row calls `ThemeCustomizer.set_token()` at once and
  updates the preview. An invalid value shows a readable message and restores
  the previous colour.
- **Reset** calls `ThemeCustomizer.reset_token()` and restores the template
  colour of that token.
- **Reset Theme** calls `ThemeCustomizer.reset_theme()` after a confirmation
  and restores all colours and the name to the state in which the theme was
  opened.

### Live preview

The right column shows representative MediaHub interface parts in a preview
frame: main background, sidebar with brand and navigation items (one active),
header, card, primary and secondary buttons, an input field, primary and
secondary text, an accent link sample and success, warning and error
indicators. The preview is restyled with `build_preview_stylesheet()` from the
complete unsaved colours on every change. It never changes the active
application theme or the application style sheet. Only **Apply Theme** changes
the running application.

### Accessibility and contrast

The contrast panel uses the existing `check_theme_contrast()` report of the
unsaved theme. It shows:

- the contrast ratio of all 21 checked foreground/background pairs,
- the WCAG AA status (4.5:1) and the WCAG AAA status (7.0:1) for each pair,
- a readable warning for every failing pair and a summary line.

Low-contrast themes stay editable and savable. No colour is changed
silently to reach a contrast target.

### Theme management

| Action | Backend call | Notes |
| --- | --- | --- |
| New Theme | `start_new_theme()` or `start_new_theme(template=...)` | Template choices: default palette, Light, Dark or Pure Black. A built-in template is copied; the built-in theme never changes. |
| Open | `load_for_editing()` | Opens the theme selected in the list. A built-in theme opens as a custom copy. |
| Save Theme | `set_name()`, `set_description()`, `save_theme()` | Writes `<id>.json` in the user theme folder atomically and updates `ThemeManager`. |
| Apply Theme | `save_theme()` when needed, then `ThemeApplication.set_theme()` | Saves, makes the theme active, restyles MediaHub at once and saves the selection in `settings.json`. |
| Rename | `set_name()`; for a saved theme `save_theme()` | Updates the name (and any other unsaved changes) in the theme file at once. A new unsaved theme only changes its session name. |
| Duplicate | `duplicate_theme()` | Copies the theme selected in the list (custom or built-in) to a new saved custom theme and opens the copy. The source never changes. |
| Delete | `delete_theme()` | Only saved custom themes. Built-in themes are refused and the button is disabled for them. Asks for confirmation. |
| Reset Theme | `reset_theme()` | Asks for confirmation when changes are unsaved. |
| Import JSON... | `import_theme()` | Asks before replacing an existing custom theme. Invalid files, built-in marked files and storage errors show a readable message. |
| Export JSON... | `export_theme()` | Exports the theme selected in the list (built-in themes for backup keep `"built_in": true`). Asks before replacing an existing file. Refuses when the theme has unsaved changes. |
| Cancel | `cancel_editing()` | Asks before discarding unsaved changes and closes the window. Closing the window or pressing Esc behaves the same way. |

Built-in protections:

- Built-in themes cannot be deleted, renamed, changed or overwritten. Opening
  one for editing starts a custom copy with an unused id.
- Pure Black Mode keeps its exact colours (`#000000` background, sidebar and
  surface, `#FFFFFF` main text, `#B3B3B3` secondary text, `#333333` borders).
- An imported theme that is marked as built-in or uses a reserved built-in id
  is refused with a readable message.

### Appearance Settings and application integration

- Appearance has a clearly visible **Customize Theme...** button that opens
  the Theme Customizer window through the Settings window.
- Saved custom themes appear in the **Custom themes** list of the Appearance
  page with their own radio buttons. Selecting one switches the active theme
  through `ThemeApplication.set_theme()`; built-in radio buttons still work as
  before.
- A theme switch made in the customizer (Apply Theme) updates the Appearance
  page and the rest of the running interface at once and persists in the
  existing `settings.json`.
- Saving changes to the active custom theme re-applies the style sheet so the
  running application shows the new colours.
- Deleting the active custom theme falls back to the default theme and saves
  that selection.
- Errors from storage, theme validation or configuration saving are shown in
  the message line below the customizer content; the editing session stays
  open and unsaved work is not lost.
- The Theme Customizer uses the existing 14 semantic tokens, is restyled by
  the same style sheet and contains no colour values.

### Theme Customizer tests

```powershell
python -m pytest tests/test_ui_customizer_widgets.py tests/test_ui_customizer_window.py
```

Version 1.0-F adds 59 tests: 25 for the widgets (colour wheel rendering and
mouse click/drag selection, HEX and RGB validation, palette panel, token
editor, preview, contrast panel) and 26 for the customizer window and its
integration (opening from Appearance, new theme from default palette and from
all built-in templates, save and apply, persistence after restart, rename,
duplicate, delete, reset token and theme, import/export round trip and
confirmations, invalid files, built-in protection, Pure Black integrity,
cancellation, storage and configuration failures), plus 8 import checks for
the new modules. All GUI tests use the Qt offscreen platform and dispose
their windows.

Version 1.0-F test results (Linux, Python 3.12.3, PySide6 6.12.1, Qt
offscreen platform): see the Tests section below.

### Known limitations of Version 1.0-F

- The Theme Customizer was tested with the Qt offscreen platform on Linux.
  It was not viewed on a physical screen and not run on Windows; visual
  layout, font sizes and spacing on Windows are not verified.
- The colour wheel selects hue and saturation at full brightness. Exact
  brightness is set with the HEX/RGB fields, the semantic token editor or the
  palette brightness control.
- Renaming changes the display name. The theme identifier is not editable in
  the interface; use Duplicate for a new theme with a new identifier.
- Import and export use the operating system file dialogs. Automated tests
  call `import_theme_file()` and `export_theme_file()` directly with temporary
  files.
- Heavy keyboard navigation inside the three columns is limited; the controls
  are standard focusable Qt widgets.
- Version 1.0-F was built and tested with PySide6 6.12.1 on Linux.

### Deferred to later stages

- Version 1.0-G: system tray foundation.
- Later stages: Discover backend, Source Manager, readers, video player, TTS,
  Smart Preload, background services, Windows packaging.

## System tray and background tasks (Version 1.0-G)

Version 1.0-G adds a Windows-compatible system tray foundation. MediaHub can
stay available in the background while real background work is active, and it
shuts down normally when there is no such work. The tray uses
`QSystemTrayIcon` and `QMenu` from PySide6.

### System tray support

- The tray icon is created only when the setting `tray.enabled` is true and
  `QSystemTrayIcon.isSystemTrayAvailable()` reports a tray. The tooltip shows
  `MediaHub - <task status>` so the real task state is always visible.
- The icon is a clean in-memory drawing (a rounded blue tile with a white
  play mark). A green badge appears on the icon while background work is
  active. If `assets/icons/mediahub.png`, `mediahub.ico` or `mediahub.svg`
  exists, that file is used instead. No external file is required.
- No new colour values are added to page modules: the icon drawing lives in
  `app/ui/theme_application.py`, the one module that may hold colour values.
- A single click (`Trigger`) or double click (`DoubleClick`) on the tray icon
  restores the main window. A right click opens the context menu.
- When the system tray is not available, MediaHub does not crash and does
  not create a tray. The window stays a normal desktop window. Settings ->
  General shows "System tray: not available on this system" and Start
  minimized to the tray is disabled. If starting minimized to the tray is
  saved but the tray is missing, the window is shown and a warning is logged.
- The tray menu keeps the operating system's native appearance; no theme
  rule is added for the menu.

### Tray context menu

| Entry | Behaviour | Enabled state |
| --- | --- | --- |
| Open MediaHub | Shows, restores and focuses the main window; keeps the current page | Always |
| Resume Previous Session | Restores the saved last page (`startup.last_page`) and shows the window; uses only saved state, never invents progress | Always |
| Background Task Status: ... | Shows the real status text from the task service, for example "No background tasks running." | Information only (disabled) |
| Pause Background Tasks | Pauses all pausable tasks through the task service and shows a notification | Only when a pausable task exists |
| Resume Background Tasks | Resumes all paused tasks through the task service and shows a notification | Only when a paused task exists |
| Settings | Opens the existing Settings window (never a second copy) | Always |
| Exit MediaHub | Saves state, stops services, removes the tray icon and quits; asks first when tasks are active and the setting is on | Always |

Separators divide the window actions, the task actions and the Settings/Exit
actions. The status text comes from `BackgroundTaskService.status_text()`:

| Real state | Status text |
| --- | --- |
| No tasks ever registered or all removed | `No background tasks running.` |
| 1 running task | `1 background task running.` |
| 2 or more running tasks | `2 background tasks running.` (true count) |
| Only paused tasks | `Background tasks paused.` |
| Running and paused tasks | `1 background task running and 2 tasks paused.` (true counts) |
| Last finished task completed | `Last background task completed.` |
| Last finished task failed | `Background task failed: <name>.` |

### Close and minimize behaviour

| User action | No active background work | Active background work |
| --- | --- | --- |
| Close the main window (X) | Saves the last page, closes Settings, stops the task service, removes the tray icon and exits normally. MediaHub does not stay in the tray. | If the tray is available and `tray.close_to_tray_when_active` is on: saves the state, hides the window, keeps MediaHub in the tray and shows a notification. Otherwise: asks for confirmation when `tray.confirm_exit_with_active_tasks` is on, then exits normally. |
| Minimize the window | Normal minimize to the taskbar. | If the tray is available and `tray.minimize_to_tray` is on: saves the state, hides the window in the tray and notifies. Otherwise: normal minimize. |
| Exit MediaHub (tray menu) | Saves state, stops services, removes the tray icon and quits. | Asks for confirmation when `tray.confirm_exit_with_active_tasks` is on (explains that exiting stops the tasks); on Yes, exits regardless of active work; on No, stays open. |

The main window has an explicit shutdown flag (`exiting`). An explicit exit
sets it before closing, so the close event cannot loop. Shutdown is
idempotent: calling `exit_application()` or closing again is safe. The old
"Ask for confirmation before closing MediaHub" option (`general.confirm_on_exit`)
still works before these steps.

### Background task service architecture

```text
app/background/
    __init__.py   Exports BackgroundTaskService, BackgroundTask, TaskStatus
    tasks.py      TaskStatus, BackgroundTask, BackgroundTaskService
```

`BackgroundTaskService` is a small `QObject` registry that future modules
(downloads, playback, reading, Smart Preload) use. It does not run work
itself and creates no tasks on its own.

| API | Purpose |
| --- | --- |
| `register_task(task_id, name, category, *, pausable=False, status=TaskStatus.RUNNING, message="")` | Add a task; returns an immutable `BackgroundTask` snapshot |
| `unregister_task(task_id)` | Remove a task; returns `True` when it existed |
| `get_task(task_id)`, `tasks`, `active_tasks()`, `active_count`, `has_active_work`, `is_idle` | Query state |
| `set_status(task_id, status, *, message=None, progress=None)` | Change status, message and progress (clamped to 0..1) |
| `complete_task(task_id, message="")`, `fail_task(task_id, error="")` | Report completion or failure |
| `pause_task(task_id)`, `resume_task(task_id)` | Pause or resume one task (only pausable tasks can pause) |
| `pause_all()`, `resume_all()` | Pause all pausable running tasks or resume all paused tasks; return the count |
| `pausable_tasks()`, `paused_tasks()`, `resumable_tasks()`, `can_pause`, `can_resume` | Query pause/resume options |
| `status_text()` | Summary text generated from the real state |
| `shutdown()` | Idempotent stop: removes tasks and refuses new registrations |

`TaskStatus` has `pending`, `running`, `paused`, `completed`, `failed` and
`cancelled`. Pending, running and paused count as active work. A completed or
failed task is not active work, but its outcome stays in the status text.

Signals: `task_registered(str)`, `task_started(str)`,
`task_unregistered(str)`, `task_status_changed(str, str)`,
`task_completed(str, str)`, `task_failed(str, str)`, `tasks_changed()` and
`status_changed(str)`. All state changes are protected by a lock and signals
are emitted without the lock held. A worker thread can call the service; a
receiver in the GUI thread (the tray controller) gets the signals through the
Qt event queue, so menu, tooltip and icon updates happen on the GUI thread.
The service owns no threads and runs no long operation on the GUI thread.

### Notifications

Tray notifications use `QSystemTrayIcon.showMessage()` when the tray exists,
`tray.show_notifications` is on and the system supports messages. MediaHub
sends: "MediaHub is still running in the system tray because background tasks
are active." when it hides to the tray, "Background task completed" with the
task name, "Background task failed" with the message, "Background tasks
paused" and "Background tasks resumed" with the count. The same title and
message twice in a row is not repeated. Without a tray or without message
support, no notification is sent.

### Settings integration (Settings -> General)

| Control | Configuration option | Default |
| --- | --- | --- |
| Enable system tray integration | `tray.enabled` | `true` |
| Start minimized to the system tray (enabled only when a tray is available) | `startup.start_minimized_to_tray` | `false` |
| Minimize to the system tray while background tasks are active | `tray.minimize_to_tray` | `true` |
| Close the window to the system tray while background tasks are active | `tray.close_to_tray_when_active` | `true` |
| Ask for confirmation before exiting with active background tasks | `tray.confirm_exit_with_active_tasks` | `true` |
| Show system tray notifications | `tray.show_notifications` | `true` |

All values are saved through the existing `ConfigManager` in the existing
`settings.json`; no second settings file is created. `tray.confirm_exit_with_active_tasks`
is the only new option and has the default `true`, so older settings files
without it load with no warning. Changes to `tray.enabled` take effect at
once without a restart (the tray icon is created or removed); other tray
options are read at the moment they are needed. `startup.launch_at_login`
stays disabled and is never turned on automatically. The Background page of
Settings remains a placeholder for later background services.

### Session restoration

Resume Previous Session and the normal startup use only the saved
`startup.restore_last_page` and `startup.last_page` values plus the active
theme. The main window restores the previous navigation page and the existing
library state stays untouched. No playback or reading progress is invented
because none is saved yet.

### Tray and background task tests

```powershell
python -m pytest tests/test_background_tasks.py tests/test_ui_tray.py
```

Version 1.0-G adds 62 tests: 21 for the background task service (idle state,
registration and removal, duplicate and invalid input, status changes,
completion, failure, pause and resume, pause all and resume all, status text,
shutdown idempotency, and thread-safe updates from worker threads) and 38 for
the system tray (programmatic icon, tray-unavailable fallback, tray menu
entries and separators, enabled states, activation clicks, Open MediaHub,
Resume Previous Session, status synchronisation, pause and resume actions,
Settings without duplicates, notifications and deduplication, disabled
notifications, close with and without active tasks, minimize behaviour,
explicit exit and cancellation, shutdown idempotency, disabled tray
preference, start minimized to tray, general page tray controls, settings
persistence, old settings compatibility and live tray setting changes), plus
3 import checks for the new modules. All GUI tests use the Qt offscreen
platform with a fake tray icon and dispose their windows.

Version 1.0-G test results (Linux, Python 3.12.3, PySide6 6.12.1, Qt
offscreen platform): see the Tests section below.

### Known limitations of Version 1.0-G

- The system tray was not tested on Windows or viewed on a physical screen.
  Automated tests use the Qt offscreen platform and a fake tray icon. Real
  Windows behaviour (icon size, notification centre, click reasons, taskbar
  and tray layout) is not verified.
- The offscreen Qt platform reports no system tray, so the offscreen run
  exercises the tray-unavailable fallback and the fake-icon tests, not a real
  tray icon.
- There is no download, playback, reading or Smart Preload worker yet. The
  background task service stays idle until a later module registers a task.
  No fake task is created to demonstrate the tray.
- The Background settings page is still a placeholder; the tray controls are
  on the General page as requested.
- Start with Windows (launch at login) and automatic login startup are not
  part of this version.
- "Resume Previous Session" restores the saved page only. Media playback,
  reading position and window size changes during a session are not saved
  yet.
- Pause and Resume act on tasks that report `pausable=True`. The service
  records the state; a future worker must react to the state change.

### Deferred to later stages

- Version 1.0-H: packaging and the Version 1.0 handoff.
- Later stages: Discover backend, Source Manager, readers, video player, TTS,
  Smart Preload, background workers, Windows packaging.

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
    requirements.txt        Runtime dependencies (SQLAlchemy, PySide6)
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
        themes/             Theme engine (1.0-C), palette generator and theme
                            customizer backend (Version 1.0-D)
        ui/                 Desktop shell, pages, Settings and Theme Customizer
            pages/          The seven primary pages (Version 1.0-E)
            settings/       Settings window and its eleven section pages (1.0-E)
            customizer/     Theme Customizer window and widgets (Version 1.0-F)
            tray/           System tray icon, menu and notifications (Version 1.0-G)
        source_manager/     Source registry and detection (Version 1.3)
            adapters/       One module per website
        media/              Readers and video player (Versions 1.4 to 1.6)
        tts/                Online and offline narration (Version 1.7)
        background/         Background task service foundation (Version 1.0-G),
                            smart preload (Version 1.8)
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

The suite has 891 tests. It covers path management for the three operating
system layouts, configuration loading and repair, saving, logging setup, error
types, the entry point, database creation and initialization, sessions, schema
versions, migrations, every model, foreign keys, duplicate rules and
persistence after reopening. It also covers the theme engine: colour validation
and conversion, theme definitions and malformed theme data, the built-in
themes, the exact Pure Black Mode colours, WCAG luminance and contrast
calculations, contrast warnings, theme listing, lookup and switching,
configuration integration and persistence across restarts, missing theme
fallback and user theme files. Version 1.0-D adds 186 tests for the
monochromatic palette generator, the theme customizer editing session, preview
data, contrast updates, built-in theme protection, custom theme persistence,
rename, duplicate, delete, import, export, storage failures and Version 1.0-C
file compatibility. Version 1.0-E adds 152 tests for the desktop shell: main
window creation, default page, window title, size and minimum size, the exact
seven navigation labels and their order, Settings not being an eighth tab,
page switching, all 15 Home sections, Discover placeholders, every category
page section list, the Settings window and its 11 sections, Appearance theme
selection through `ThemeManager`, persistence after restart, Storage paths from
`AppPaths`, General saves through `ConfigManager`, save failures, Light, Dark
and Pure Black Mode style sheets, semantic token use, no hard-coded colours in
page modules, `--version`, `--check` without PySide6 or a display, normal
startup with the desktop window, missing-PySide6 handling and clean database
shutdown. Version 1.0-F adds 59 tests: 25 for the Theme Customizer widgets
(colour wheel rendering and mouse selection, HEX/RGB validation, palette
panel, semantic token editor, live preview, contrast panel), 26 for the
customizer window and its integration (opening from Appearance, theme
creation from templates, save/apply, persistence after restart, rename,
duplicate, delete, reset, import/export, built-in protection, Pure Black
integrity, cancellation, storage and configuration failures) and 8 import
checks for the new modules. Version 1.0-G adds 62 tests in
`tests/test_background_tasks.py` and `tests/test_ui_tray.py` (background task
service, tray icon, tray menu actions, pause/resume, notifications, close and
minimize behaviour, explicit exit, settings persistence, session restoration,
tray-unavailable fallback, shutdown cleanup, thread-safe task updates and
runtime tray setting changes) plus 3 import checks for the new modules.

Version 1.0-G test results (Linux, Python 3.12.3, PySide6 6.12.1, Qt
offscreen platform): `891 passed` in the workspace and `891 passed` from a
fresh extraction of `MediaHub-v1.0-G.zip`. The 62 new tests and all tests
from Versions 1.0-A to 1.0-F still pass. No Windows test run was performed
because this build is made on Linux; Windows tray behaviour (icon size,
notification centre, click reasons, taskbar and tray layout) is not verified
on a Windows machine. The interface was not viewed on a physical screen and
no real operating system tray was used.

## Development stages

| Stage | Content | Status |
| --- | --- | --- |
| 1.0-A | Project skeleton, paths, configuration, logging, errors | Done |
| 1.0-B | SQLite base: models, session, schema versions | Done |
| 1.0-C | Theme engine, semantic colours, default themes, Pure Black Mode | Done |
| 1.0-D | Colour palette generator and theme customizer logic | Done |
| 1.0-E | Desktop shell, seven tabs, pages, Settings | Done |
| 1.0-F | Theme Customizer interface | Done |
| 1.0-G | System tray foundation | Done |
| 1.0-H | Packaging and Version 1.0 handoff | Planned |

Later versions: personal library (1.1), discover and metadata (1.2), source
manager (1.3), manga reader (1.4), novel reader (1.5), video player (1.6),
text-to-speech (1.7), background services and smart preload (1.8), testing
(1.9), Windows release (2.0).

## Development rules

- Never bypass DRM, logins, CAPTCHAs or access controls of a source.
- Keep secrets and API keys out of the source code.
- Keep website-specific code in `app/source_manager/adapters`.
- Do not hard-code colours outside the theme package and the central style
  sheet helper `app/ui/theme_application.py`.
- Update this file and `requirements.txt` with every version.
