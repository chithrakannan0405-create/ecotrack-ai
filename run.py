"""CLI entry point and WSGI target for EcoTrack AI."""

import argparse
import os
from pathlib import Path
from app import create_app
from app.db import init_sqlite_db
from database.seed_helper import seed_sample_data

app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EcoTrack AI server or initialize database")
    parser.add_argument("--init-sqlite", action="store_true", help="Create SQLite schema if DB_BACKEND=sqlite")
    parser.add_argument("--seed", action="store_true", help="Seed sample users, reports, and logs")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "5000")))
    args = parser.parse_args()

    if args.init_sqlite or args.seed:
        with app.app_context():
            if args.init_sqlite:
                if app.config["DB_BACKEND"] != "sqlite":
                    raise SystemExit("--init-sqlite requires DB_BACKEND=sqlite")
                schema_path = Path(__file__).resolve().parent / "database" / "sqlite_schema.sql"
                init_sqlite_db(schema_path)
                print(f"Initialized SQLite schema at {app.config['SQLITE_PATH']}")
            if args.seed:
                result = seed_sample_data()
                print(f"Seed result: {result}")
        if not (args.host or args.port):
            return
        if args.init_sqlite or args.seed:
            # If invoked purely for setup flags, exit cleanly unless user wants server started
            if os.getenv("ECOTRACK_SERVE_AFTER_SETUP", "0") != "1":
                return

    app.run(host=args.host, port=args.port, debug=os.getenv("FLASK_DEBUG", "0") == "1")


if __name__ == "__main__":
    main()
