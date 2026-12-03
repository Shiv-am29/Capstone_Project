"""Standalone CRUD demonstration on a temporary SQLite database.

Run from the project root: python -m examples.sqlite_crud_demo
The live netpulse.db is never touched.
"""

import tempfile
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import init_db
from app.db.models import DeviceRow


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        engine = create_engine(f"sqlite:///{Path(directory) / 'demo.db'}")
        init_db(engine)

        with Session(engine) as session:
            print("CREATE: insert a sample device with session.add().")
            session.add(
                DeviceRow(
                    device_id="DEMO-1",
                    name="Demo Router",
                    device_type="router",
                    ip_address="10.0.0.1",
                    status="online",
                )
            )
            session.commit()

            print("READ: select the device back with select().")
            device = session.scalars(
                select(DeviceRow).where(DeviceRow.device_id == "DEMO-1")
            ).one()
            print(f"  {device.device_id} {device.name} status={device.status}")

            print("UPDATE: change an attribute; SQLAlchemy emits the UPDATE.")
            device.status = "offline"
            session.commit()
            print(f"  status is now {session.get(DeviceRow, 'DEMO-1').status}")

            print("DELETE: remove the row with session.delete().")
            session.delete(device)
            session.commit()
            remaining = session.scalars(select(DeviceRow)).all()
            print(f"  devices remaining: {len(remaining)}")

        engine.dispose()
        print("Temporary database removed; no NetPulse data was changed.")


if __name__ == "__main__":
    main()
