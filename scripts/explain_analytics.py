"""Print EXPLAIN QUERY PLAN for every analytics query.

Run: python scripts/explain_analytics.py [--database PATH]

The database is opened read-only, so nothing is written. Without an index on
alerts(device_id, timestamp), the alert queries scan the whole alerts table; the app
creates that index at startup (see init_db) and the plans then show it being used.
"""

import argparse
import sys
from pathlib import Path
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    # Lets `python scripts/explain_analytics.py` import the app package.
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.repositories.analytics_repository import analytics_queries  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="EXPLAIN QUERY PLAN for the analytics queries.")
    parser.add_argument(
        "--database",
        default=str(PROJECT_ROOT / "netpulse.db"),
        help="SQLite file to inspect (default: the project's netpulse.db)",
    )
    path = Path(parser.parse_args().database).resolve()
    if not path.is_file():
        sys.exit(f"No database file at {path}")

    engine = create_engine(f"sqlite:///file:{quote(str(path))}?mode=ro&uri=true")
    with Session(engine) as session:
        print(f"Query plans for {path} (opened read-only)")
        for name, statement in analytics_queries().items():
            sql = str(
                statement.compile(
                    dialect=engine.dialect, compile_kwargs={"literal_binds": True}
                )
            )
            plan = session.connection().exec_driver_sql("EXPLAIN QUERY PLAN " + sql)
            print(f"\n{name}\n  SQL : {' '.join(sql.split())}")
            for row in plan:
                print(f"  plan: {row[3]}")
    engine.dispose()


if __name__ == "__main__":
    main()
