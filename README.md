# Listabob

A flexible list management web app for organizing data in customizable tables with multiple column types. Similar to Airtable or Notion databases.

## Features

### Lists & Data Management
- **Custom Lists** - Create unlimited lists with custom columns and data types
- **Multiple Column Types** - Text, Number, Currency, Date, DateTime, Choice, Multiple Choice, Boolean (Yes/No), Rating, Hyperlink
- **Inline Editing** - Click any cell to edit directly with type-specific editors
- **Favorites** - Mark lists as favorites for quick access in the sidebar

### Column Management
- **Add Columns** - Create columns with various data types
- **Edit Columns** - Rename columns, modify options for choice fields
- **Delete Columns** - Remove columns (with confirmation)
- **Reorder Columns** - Drag-and-drop column headers to rearrange
- **Column Type Conversion** - Convert Text columns to Choice or Multiple Choice (existing values become options)

### Filtering & Sorting
- **Row Sorting** - Click column headers to sort ascending/descending (persisted)
- **Filter Panel** - Filter by any column with checkbox selection
- **Saved Filters** - Save filter configurations with custom names for quick access
- **Case-Insensitive Filtering** - Text filters match regardless of case

### Import & Export
- **CSV Import** - Import data from CSV files with:
  - Drag-and-drop file upload
  - Automatic column type detection (dates, numbers, booleans, choices, etc.)
  - Header row detection
  - Preview before importing
- **CSV Export** - Export lists to CSV with or without headers

### User Interface
- **Responsive Design** - Works on desktop and mobile devices
- **Collapsible Sidebar** - Toggle sidebar visibility on mobile
- **Dark/Light Mode** - Theme toggle with system preference detection
- **Accessible Modals** - Full keyboard navigation, focus management, and screen reader support
- **Item Count** - Always visible count of items (with filtered count when filtering)
- **Search with ESC to Clear** - Search box across all fields; press ESC to clear
- **Tabbed System Settings** - Settings modal organized into tabs (Overview, Preferences, Backup) to reduce scrolling

### Data Integrity
- **Recycle Bin** - Deleted items are soft-deleted and can be restored from the recycle bin
- **Undo Support** - Recover deleted data without permanent loss

### External REST API

A token-authenticated REST API (`/api/v1`) for integrating Listabob with external tools and scripts:

- **List & item access** - Read lists and items from external apps
- **Create / update / delete items** - Full CRUD via HTTP with column-name-based field addressing
- **Soft deletes** - Deleted items land in the recycle bin and can be restored from the UI
- **Bearer token auth** - Obtained via `POST /api/auth/login`

See [API_DOCUMENTATION.md](API_DOCUMENTATION.md) for the full endpoint reference and a Python quick-start. A reusable Python client is in [`examples/listabob_client.py`](examples/listabob_client.py).

### Other Features
- **Rename Lists** - Update list names from the menu
- **Delete Lists** - Remove lists with confirmation
- **New Row Visibility** - Newly added rows appear at the bottom and are highlighted
- **Persistent Views** - Sort order, column positions, and filters are saved automatically
- **Offline Support** - PWA functionality for improved performance and offline capabilities
- **Version Display** - Current build version shown in the System Settings modal (Overview tab)

## Tech Stack

- **Backend**: Python, FastAPI, SQLAlchemy, SQLite
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, daisyUI, TanStack Query

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js 18+

### Configuration

Before starting, create a config file for authentication:

```bash
# Copy the example config
cp config.example.json config.json

# Edit config.json and set your password
```

**config.json format:**
```json
{
  "password": "your-own-password",
  "backup_path": "",
  "port": 8000
}
```

- `password`: The password for signing in. On first start it is replaced by a hash (`password_hash`). To reset a forgotten password, add `password` back and restart. Defaults and placeholders are not accepted; if no real password is set, one is generated in `initial-password.txt` next to `config.json`.
- `revoke_timestamp`: Added automatically. Change it to sign out every browser and API client.
- `backup_path`: Folder for backups. It can only be set here, not in the app. Defaults to `backups` in the data folder.
- `port`: Used by the packaged app.

Set `LISTABOB_CONFIG_PATH` or `LISTABOB_DATA_DIR` to keep the config or data somewhere else.

> **Note:** `config.json` is gitignored and will not be committed to the repository.

### Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the server
python -m uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

The app will be available at `http://localhost:5173`

### Backend Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m unittest discover -s tests
```

## Running in Docker (Linux)

This is how Listabob is hosted. See [OPERATIONS.md](OPERATIONS.md) for the live setup: deploying, internet access, backups and recovery.

The container serves the app and its frontend on one port. Data lives outside it:

```
~/listabob/
├── app/        this repository
├── data/       listabob.db, config.json, uploads, logs
├── backups/    nightly backups
└── rclone/     OneDrive login and backup encryption key
```

```bash
mkdir -p ~/listabob/{data,backups,rclone} && chmod 700 ~/listabob/{data,backups,rclone}
git clone https://github.com/jefflord-pmg/Listabob.git ~/listabob/app
cd ~/listabob/app
./deploy.sh
```

- Run `./deploy.sh` again to update: it pulls, rebuilds and restarts.
- The app listens on `127.0.0.1:8654` on the host only.
- On a new install, the first password is in `data/initial-password.txt`.
- The container runs as user 1000. If yours differs (`id -u`), set `LISTABOB_UID` and `LISTABOB_GID` in `.env`.
- For public access through a Cloudflare Tunnel, put `TUNNEL_TOKEN=...` and `COMPOSE_PROFILES=tunnel` in `.env`, and point the tunnel's hostname at `http://listabob:8000`.
- Keep `data/` on a local disk and never run two copies of the app against it.

### Backups

The `backup` container saves the database, `config.json` and uploads every night at 3:00. It checks each backup, then uploads an encrypted copy to OneDrive. It keeps 14 daily, 8 weekly and 12 monthly backups. System Settings shows the last backup, and every page shows a warning when they fall more than 2 days behind.

First-time setup, from `~/listabob/app`:

```bash
# Connect OneDrive. From another computer, use: ssh -L 53682:localhost:53682 user@host
docker run --rm -it --network host --user 1000:1000 -v ~/listabob/rclone:/config/rclone rclone/rclone:1 config
# Name it "onedrive". Then create the encryption password and store it somewhere safe:
./setup-encryption.sh
```

```bash
docker compose run --rm backup now    # Back up now
./restore.sh                          # List backups
./restore.sh NAME                     # Restore one; the current data is kept aside
```

To open the backups on a new machine, see [Recovering on a new machine](OPERATIONS.md#recovering-on-a-new-machine).

## Usage

### Getting Started
1. **Create a List** - Click "New List" on the home page
2. **Add Columns** - Click the "+ Column" button to add columns with different data types
3. **Add Rows** - Click "Add Row" at the bottom of the table
4. **Edit Cells** - Click any cell to edit its value

### Working with Columns
- **Reorder** - Drag column headers using the grip handle (⠿) to rearrange
- **Sort** - Click a column name to sort (click again to toggle direction, third click clears)
- **Edit** - Click the gear icon (⚙) on a column header to rename, edit options, or delete
- **Convert Type** - In the edit panel, convert Text columns to Choice/Multiple Choice

### Filtering Data
1. Click the **Filter** button to open the filter panel
2. Check values to include in the filter for each column
3. Multiple column filters are combined with AND logic
4. Click **Save Filter** to save the current filter with a name
5. Use the **Saved Filters** dropdown to quickly apply saved filters

### Importing Data
1. Click the menu (⋮) on any list or use "Import CSV" from the home page
2. Drag and drop a CSV file or click to browse
3. Enter a name for the new list
4. Check "First row contains column names" if applicable
5. Review and adjust detected column types
6. Click "Import" to create the list with data

### Exporting Data
1. Open a list and click the menu (⋮)
2. Choose "With Headers" or "Without Headers" under Export CSV

## Project Structure

```
Listabob/
├── backend/
│   ├── app/
│   │   ├── api/              # API route handlers
│   │   │   ├── auth.py       # Authentication endpoints
│   │   │   ├── exports.py    # CSV export endpoints
│   │   │   ├── external.py   # External REST API (/api/v1)
│   │   │   ├── imports.py    # CSV import endpoints
│   │   │   ├── items.py      # Item/row management
│   │   │   ├── lists.py      # List management
│   │   │   ├── system.py     # System/config endpoints
│   │   │   ├── templates.py  # Template endpoints
│   │   │   └── views.py      # View management
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # Business logic services
│   │   ├── utils/            # Utility functions
│   │   ├── config.py         # Configuration loader
│   │   ├── database.py       # Database connection/session
│   │   ├── logger.py         # Logging configuration
│   │   ├── main.py           # FastAPI application setup
│   │   ├── migrations.py     # Database migrations
│   │   └── __init__.py
│   ├── requirements.txt
│   └── run_standalone.py     # Entry point for standalone executable
├── frontend/
│   ├── src/
│   │   ├── api/              # API client functions
│   │   ├── components/
│   │   │   ├── cells/        # Cell editor components
│   │   │   ├── columns/      # Column management components
│   │   │   ├── import/       # CSV import components
│   │   │   ├── layout/       # Layout components (Sidebar, etc.)
│   │   │   ├── list/         # List-related components
│   │   │   ├── ui/           # Reusable UI components (Modal, etc.)
│   │   │   └── views/        # View components (GridView, FilterPanel)
│   │   ├── contexts/         # React Context providers (Auth, Settings)
│   │   ├── hooks/            # Custom React hooks (TanStack Query integrations)
│   │   ├── pages/            # Page components
│   │   ├── types/            # TypeScript type definitions
│   │   ├── assets/           # Static assets (images, icons, etc.)
│   │   ├── App.tsx           # Root React component
│   │   ├── main.tsx          # Application entry point
│   │   └── index.css         # Global styles
│   ├── package.json
│   └── vite.config.ts        # Vite configuration
├── data/                     # SQLite database location (generated at runtime)
├── examples/                 # Example scripts (e.g., listabob_client.py)
├── build.bat                 # Build script for standalone executable
├── listabob.spec             # PyInstaller configuration
├── API_DOCUMENTATION.md      # External REST API reference
├── config.json               # Configuration file (gitignored)
├── config.example.json       # Example configuration
└── README.md
```

## Building & Releases (retired)

> The Windows app is no longer used or released. Listabob now runs in Docker on Linux. These steps remain only until the Windows files are removed.

### Download Releases

Pre-built releases are available at: https://github.com/jefflord-pmg/Listabob/releases

### Building the Executable

To package Listabob as a standalone Windows executable:

```bash
# From the project root directory
build.bat          # Show the menu
build.bat deploy   # Build and deploy locally, no prompts
build.bat build    # Build only, no prompts
build.bat copy     # Deploy the existing build, no prompts
```

Deploying never changes the live `data` folder or `config.json`. A copy of both is saved in `deploy_backups` in the install folder first.

This will:
1. Build the frontend with `npm run build`
2. Install PyInstaller (if needed)
3. Create the executable using the `listabob.spec` file

Output will be in `dist\Listabob\`. The entire folder can be distributed.

### Creating a New Release

1. Build the executable with `build.bat`
2. Archive the `dist\Listabob` folder (e.g., to `Listabob.7z`)
3. Upload to GitHub releases:

```bash
gh release create "v1.0.0" Listabob.7z
```

For preview releases:
```bash
gh release create "preview-1" Listabob.7z
```

## Build Troubleshooting

### 2026-10-10

**PyInstaller fails with "icon image ... is not in the correct format"**
- Cause: `listabob.spec` uses `frontend/public/lb-1.jpg`. On Windows, PyInstaller accepts only `.exe` or `.ico` icons and converts `.jpg` only when Pillow is installed in the build venv.
- Fix: `backend\venv\Scripts\python.exe -m pip install pillow`, then run `build.bat` again. Alternatively, convert the icon to `.ico` and update `icon=` in `listabob.spec`.

**Packaged exe fails with `ModuleNotFoundError: No module named 'uvicorn'`**
- Cause: The build venv was missing the app's dependencies. `build.bat` installs only PyInstaller, not `backend\requirements.txt`.
- Fix: `backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt`, then run `build.bat` again.

**Installed app uses default settings (port 8000, your password is rejected)**
- Cause: The `config.json` in the install folder (`C:\Users\<YourUsername>\AppData\Local\Listabob\`) was replaced with defaults. The cause is not yet known. The app creates a new config with a generated password when the file is missing.
- Fix: Restore `config.json` from your backup, then restart the app.

**Wrong port: the app is not on the port you expect**
- The port is set by `"port"` in `config.json` (default 8000). Your install may use another port, such as 8654.
- Development: the backend runs on port 8000 and the Vite dev server on 5173. Use http://localhost:5173 while developing.
- Packaged app: the backend serves the frontend too, so use the backend port (http://localhost:8000 by default).

**Frontend server (development only)**
- The Vite dev server (port 5173) compiles the React code and hot-reloads while you develop. The packaged app doesn't need it.
- `npm run build` compiles the frontend once into `frontend/dist`, and the backend serves those files. Rebuild only after frontend source changes; `build.bat` does this.

**`dist\Listabob\config.json` missing after a test run**
- Cause: Running the exe from `dist\Listabob` creates a default `config.json` there. A later rebuild (`build.bat`, which runs PyInstaller with `--clean`) deletes the whole `dist\Listabob` folder, including that file.
- This is expected. Keep your real settings in the installed copy under `AppData\Local\Listabob`, not in `dist`.

## License

MIT
