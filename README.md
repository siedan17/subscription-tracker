# Subscription Tracker

Desktop app for tracking recurring subscriptions. Built with Flask + Tabulator.js, packaged as a single executable via PyInstaller.

## Quick Start

```bash
poetry install
poetry run python app.py
```

## Build

```bash
./build.sh
# Output: dist/subscription-tracker + dist/config.yml
```

## Configuration

All machine-specific settings live in `config.yml`. The app works without it (defaults apply), but you can create or edit it to customize behavior.

### Creating `config.yml`

Copy this template into a file named `config.yml` in the project root (or next to the built executable):

```yaml
# Directory where database files are stored (~ expands to home directory)
data_dir: ~/subscription-tracker

# Server bind address
#   127.0.0.1 = local only (default)
#   0.0.0.0   = accessible from network
host: 127.0.0.1

# Server port (0 = automatically find a free port)
port: 0

# Browser to open on startup
#   auto    - try Chrome, then Firefox, then system default
#   chrome  - Google Chrome / Chromium
#   firefox - Mozilla Firefox
#   none    - don't open a browser
browser: auto

# Whether to automatically open the browser when the server starts
open_browser: true

# Application name (used for the built executable filename)
app_name: subscription-tracker
```

### Settings Reference

| Key | Default | Description |
|-----|---------|-------------|
| `data_dir` | `~/subscription-tracker` | Where `.db` files are stored. Supports `~` for home directory. |
| `host` | `127.0.0.1` | Bind address. Use `0.0.0.0` to allow network access. |
| `port` | `0` | Port number. `0` picks a random free port. |
| `browser` | `auto` | Which browser to launch: `auto`, `chrome`, `firefox`, or `none`. |
| `open_browser` | `true` | Set to `false` to skip opening a browser on startup. |
| `app_name` | `subscription-tracker` | Name of the built executable (used by `build.sh`). |

### Where the config is loaded from

- **Development**: `config.yml` in the project root (next to `app.py`)
- **Built executable**: `config.yml` next to the executable in `dist/`
- **Missing file**: All settings fall back to defaults shown above
