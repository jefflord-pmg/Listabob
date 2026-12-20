# Copilot Instructions for Listabob

## Architecture

Listabob is a list management web app (think Airtable-lite) with a Python/FastAPI backend and React/TypeScript frontend, hosted in Docker on a Linux VM. Development happens on Windows.

**Backend** (`backend/app/`): FastAPI REST API with SQLAlchemy ORM over SQLite. All API routes are prefixed with `/api`. In production, the backend also serves the built frontend as static files with SPA fallback routing.

**Frontend** (`frontend/src/`): React 19 SPA using Vite. In development, Vite proxies `/api` requests to `http://localhost:8000`. Uses TanStack Query for server state, React Context for auth/settings, and Tailwind CSS v4 + daisyUI 5 for styling.

**Hosting**: `compose.yaml` runs three containers: `listabob` (backend plus built frontend, from `Dockerfile`), `backup` (`backup/backup.py`, nightly backups to disk and encrypted OneDrive) and `cloudflared` (public access). Data is mounted at `/data` and backups at `/backups`. See `OPERATIONS.md`.

**Public exposure**: the app is on the internet with only its own login in front. Every data endpoint must require authentication, and this repository is public, so never commit secrets or private addresses.

**Retired**: `build.bat`, `listabob.spec`, `backend/run_standalone.py` and the `sys.frozen` code paths belong to the old Windows app and will be removed.

### Data model

The core entity hierarchy is: **List → Column + Item → ItemValue**. Lists own columns (typed schema) and items (rows). Each ItemValue stores data in a type-specific field (`value_text`, `value_number`, `value_date`, `value_boolean`, `value_json`) based on the column type. Items support soft deletion via `deleted_at` timestamp. All primary keys are string UUIDs.

Column types: `text`, `number`, `currency`, `date`, `datetime`, `choice`, `multiple_choice`, `boolean`, `hyperlink`, `rating` (plus `image`, `attachment`, `person`, `location` defined but less used). Column-specific config (choices, defaults, formatting) is stored in a JSON `config` field.

Views store their filter/sort/grouping configuration in a JSON `config` field. View types: `grid`, `gallery`, `calendar`, `board`.

### Authentication

Single password, stored as a scrypt hash in `config.json` (all access goes through `backend/app/config_store.py`). Login creates a random session token; only its hash is stored, in the `auth_sessions` table. The web app uses an HttpOnly cookie and API clients use a bearer token. Every router except `auth` is included in `main.py` with the `require_auth` dependency. Changing the password or `revoke_timestamp` invalidates all sessions.

## Commands

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev       # Dev server at localhost:5173 (proxies /api to :8000)
npm run build     # TypeScript check + Vite production build
npm run lint      # ESLint (TypeScript + React Hooks rules)
```

### Deploy

Push to GitHub, then on the Linux host:

```bash
~/listabob/app/deploy.sh   # Pulls, rebuilds, restarts, waits until healthy
```

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m unittest discover -s tests
```

No frontend test runner is configured.

## Conventions

### Backend

- **Route organization**: One file per resource in `backend/app/api/`. Each exports an `APIRouter` included in `main.py` with `/api` prefix.
- **Dependency injection**: Routes receive `db: Session = Depends(get_db)` for database access.
- **Schemas**: All Pydantic models are in `backend/app/schemas/__init__.py` with `from_attributes = True` for SQLAlchemy compatibility.
- **Models**: All SQLAlchemy models are in `backend/app/models/__init__.py`.
- **Migrations**: Lightweight inline migrations in `backend/app/migrations.py` (ALTER TABLE statements), not Alembic migration files.
- **Status codes**: 201 for creation, 204 for deletion, 404 for not found, 401 for auth failures.
- **Config file**: `config.json` at project root (dev) or `/data/config.json` (Docker, set by `LISTABOB_CONFIG_PATH`). Fields: `password_hash`, `revoke_timestamp`, `backup_path`, `port`.

### Frontend

- **API calls**: Axios client in `frontend/src/api/client.ts` with `baseURL: '/api'`. Resource-specific functions in `src/api/lists.ts` and `src/api/items.ts`.
- **Data fetching**: All server state goes through TanStack Query hooks in `src/hooks/`. Mutations invalidate related query keys to keep UI in sync. Query stale time is 60 seconds with 1 retry.
- **Component structure**: Components are organized by domain under `src/components/` — `cells/` (type-specific cell renderers), `columns/` (column management), `list/` (list cards/creation), `views/` (grid view, filter panel), `layout/` (sidebar, main layout), `ui/` (reusable Modal, ConfirmModal), `import/` (CSV import).
- **Styling**: Tailwind CSS v4 utility classes + daisyUI component classes (e.g., `btn`, `btn-primary`, `card`, `modal`, `input-bordered`). Two themes: `light` (default) and `dark`. Theme stored in `data-theme` HTML attribute and localStorage.
- **TypeScript**: Strict mode enabled. Core types in `src/types/index.ts`.
- **State**: React Query for server state, `AuthContext` and `SettingsContext` for app-wide state, `useState` for local UI state.
