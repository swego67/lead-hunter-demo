"""Start the loopback workspace without shadowing Python's platform module."""
import argparse
import logging
import getpass
import os
import sys
import webbrowser
from pathlib import Path

from platform_app.server import create_server
from platform_app.google_access import GoogleAccess
from platform_app.google_places import PlacesError


def main():
    root = Path(__file__).resolve().parent
    # A completed setup owns its browser; legacy installs keep using their cache.
    if (root / '.browsers').is_dir():
        os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(root / '.browsers')
    parser = argparse.ArgumentParser(description="Lead Hunter · локальное рабочее пространство")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--database", type=Path, default=root / "data/platform.sqlite3")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--google-live", action="store_true", help="Включить личный просмотр Places; требует ключ и проверенные условия")
    parser.add_argument("--google-terms-reviewed", action="store_true", help="Вы ознакомились с условиями Google для своего сценария")
    parser.add_argument("--google-daily-limit", type=int, default=30)
    parser.add_argument("--google-monthly-limit", type=int, default=900)
    args = parser.parse_args()
    try:
        key = ""
        if args.google_live:
            if not args.google_terms_reviewed:
                parser.error("Прочитайте docs/GOOGLE_SETUP.md и условия Google; для включения нужен --google-terms-reviewed")
            key = os.environ.get("GOOGLE_PLACES_API_KEY", "")
            if not key and sys.stdin.isatty():
                key = getpass.getpass("Google Places API key (hidden, memory only): ")
        access = GoogleAccess(args.google_live, args.google_terms_reviewed, key, args.google_daily_limit, args.google_monthly_limit)
        if args.google_live:
            access.check()
    except (ValueError, PlacesError) as exc:
        parser.error(str(exc))
    directory = root / "data"
    directory.mkdir(exist_ok=True)
    logging.basicConfig(filename=directory / "platform.log", level=logging.INFO, encoding="utf-8")
    try:
        server = create_server(args.database, args.port, google_access=access)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    address = server.workspace.base_url
    print(f"Lead Hunter: {address}", flush=True)
    print("Local development only. Stop: Ctrl+C", flush=True)
    if args.open:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.workspace.close()


if __name__ == "__main__":
    main()
