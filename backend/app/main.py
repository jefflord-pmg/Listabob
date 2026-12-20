import sys
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from app.config import settings
from app.config_store import load_config
from app.database import engine, Base
from app.api import lists, items, views, templates, imports, exports, auth, system, external
from app.api.dependencies import require_auth
from app.migrations import run_migrations
from app.logger import get_logger

log = get_logger("listabob")

# Run lightweight migrations for existing databases (before create_all for new ones)
run_migrations()
# Create or upgrade config.json now rather than on the first request
load_config()
log.info("Listabob starting up")

# Create database tables
Base.metadata.create_all(bind=engine)

# The interactive docs and schema are off because they would be public.
app = FastAPI(
    title=settings.app_name,
    description="A smart information-tracking app for managing lists and structured data",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Public: login, logout and session check
app.include_router(auth.router, prefix="/api")

# Everything else requires a valid session.
# tests/test_security.py fails if a route is added without it.
protected = [Depends(require_auth)]
app.include_router(lists.router, prefix="/api", dependencies=protected)
app.include_router(items.router, prefix="/api", dependencies=protected)
app.include_router(views.router, prefix="/api", dependencies=protected)
app.include_router(templates.router, prefix="/api", dependencies=protected)
app.include_router(imports.router, prefix="/api", dependencies=protected)
app.include_router(exports.router, prefix="/api", dependencies=protected)
app.include_router(external.router, prefix="/api", dependencies=protected)
app.include_router(system.router, dependencies=protected)


@app.get("/api/health")
def health_check():
    return {"status": "healthy"}


def get_static_dir() -> Path:
    """Location of the built frontend."""
    if getattr(sys, 'frozen', False):
        # Running as exe - PyInstaller puts data in _MEIPASS or _internal
        if hasattr(sys, '_MEIPASS'):
            return Path(sys._MEIPASS) / 'static'
        return Path(sys.executable).parent / '_internal' / 'static'
    return Path(__file__).parent.parent.parent / 'frontend' / 'dist'


def index_static_files(static_dir: Path) -> dict[str, Path]:
    """
    Map URL paths to the files that may be served. Requests are looked up here
    and never joined into a filesystem path, so they can't escape the folder.
    """
    return {
        path.relative_to(static_dir).as_posix(): path
        for path in static_dir.rglob('*')
        if path.is_file()
    }


static_dir = get_static_dir()
static_files = index_static_files(static_dir) if static_dir.exists() else {}
log.info("Serving %d static files from %s", len(static_files), static_dir)


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")

    file_path = static_files.get(full_path)
    if file_path and full_path.startswith("assets/"):
        # Vite puts a content hash in these names, so they never change
        return FileResponse(file_path, headers={"Cache-Control": "public, max-age=31536000, immutable"})
    if file_path:
        return FileResponse(file_path, headers={"Cache-Control": "no-cache"})

    # A missing asset is an error, not a page
    if full_path.startswith("assets/") or "index.html" not in static_files:
        raise HTTPException(status_code=404, detail="Not found")

    # Otherwise serve index.html for SPA routing
    return FileResponse(static_files["index.html"], headers={"Cache-Control": "no-cache"})
