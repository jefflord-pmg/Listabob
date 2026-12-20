"""
Listabob - Standalone Application Entry Point
This is used when building the executable with PyInstaller.
"""
import os
import sys
from pathlib import Path

# Determine if running as exe or script
if getattr(sys, 'frozen', False):
    # Running as compiled exe
    BASE_DIR = Path(sys.executable).parent
else:
    # Running as script
    BASE_DIR = Path(__file__).parent

os.environ['LISTABOB_DATA_DIR'] = str(BASE_DIR / 'data')

# Ensure data directory exists
data_dir = Path(os.environ['LISTABOB_DATA_DIR'])
data_dir.mkdir(exist_ok=True)


def main():
    # If running without console, redirect stdout/stderr to a log file
    if getattr(sys, 'frozen', False) and sys.stdout is None:
        log_file = data_dir / 'listabob.log'
        sys.stdout = open(log_file, 'a', buffering=1, encoding='utf-8')
        sys.stderr = sys.stdout

    import uvicorn
    from app.config_store import CONFIG_PATH, load_config

    # Creates config.json with a generated password if it doesn't exist
    port = load_config().get('port', 8000)

    print("=" * 50)
    print("  Listabob - List Management Application")
    print("=" * 50)
    print(f"Data directory: {data_dir}")
    print(f"Config file: {CONFIG_PATH}")
    print()
    print(f"Server running at http://localhost:{port}")
    print("=" * 50)

    # Start the server
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        log_level="info",
        reload=False
    )


if __name__ == "__main__":
    main()
