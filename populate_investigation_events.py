
import os
from datetime import datetime, date, time
from sqlalchemy import (
    create_engine, MetaData, Table, select, insert, and_
)
from sqlalchemy.engine import URL
from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    if DATABASE_URL.startswith("mysql://"):
        DATABASE_URL = DATABASE_URL.replace(
            "mysql://", "mysql+pymysql://", 1
        )
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
else:
    db_user = os.getenv("DB_USER") or os.getenv("DB_USERNAME") or "root"
    db_password = os.getenv("DB_PASSWORD") or os.getenv("DB_PASS") or ""
    db_host = os.getenv("DB_HOST") or "localhost"
    db_port = int(os.getenv("DB_PORT") or 3307)
    db_name = os.getenv("DB_NAME") or "case-system"

    database_url = URL.create(
        drivername="mysql+pymysql",
        username=db_user,
        password=db_password,
        host=db_host,
        port=db_port,
        database=db_name
    )

    engine = create_engine(database_url, pool_pre_ping=True)


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def to_datetime(value):
    """Convert supported date/time values to datetime."""

    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return datetime.combine(value, time.min)

    if isinstance(value, str):
        value = value.strip()

        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S"
        ):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue

    return None


def add_event(events_table, existing, fir_id, event_type,
              title, description, event_date):

    if event_date is None:
        return False

    event_date = to_datetime(event_date)

    if event_date is None:
        return False

    # Avoid duplicate events for the same FIR/type/date.
    duplicate_key = (fir_id, event_type, event_date)

    if duplicate_key in existing:
        return False

    existing.add(duplicate_key)

    return {
        "fir_id": fir_id,
        "event_type": event_type,
        "title": title,
        "description": description,
        "event_date": event_date,
        "created_by": None
    }


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def populate_events():

    metadata = MetaData()

    firs = Table(
        "firs",
        metadata,
        autoload_with=engine
    )

    events_table = Table(
        "investigation_events",
        metadata,
        autoload_with=engine
    )

    required_fir_columns = {"id", "created_at"}
    available_fir_columns = set(firs.c.keys())

    missing = required_fir_columns - available_fir_columns

    if missing:
        raise RuntimeError(
            f"Missing required FIR columns: {missing}"
        )

    # Select only the columns needed by this script.
    wanted_columns = [
        "id",
        "created_at",
        "incident_date",
        "incident_time",
        "assigned_to",
        "assigned_at"
    ]

    selected_columns = [
        firs.c[name]
        for name in wanted_columns
        if name in available_fir_columns
    ]

    # Latest maximum 100 existing FIRs.
    fir_query = (
        select(*selected_columns)
        .order_by(
            firs.c.created_at.desc(),
            firs.c.id.desc()
        )
        .limit(100)
    )

    inserted_count = 0
    skipped_count = 0

    with engine.begin() as connection:

        fir_rows = connection.execute(
            fir_query
        ).mappings().all()

        if not fir_rows:
            print("No FIR records found.")
            return

        fir_ids = [row["id"] for row in fir_rows]

        # Load existing events for these FIRs.
        existing_rows = connection.execute(
            select(
                events_table.c.fir_id,
                events_table.c.event_type,
                events_table.c.event_date
            ).where(
                events_table.c.fir_id.in_(fir_ids)
            )
        ).mappings().all()

        existing = {
            (
                row["fir_id"],
                row["event_type"],
                to_datetime(row["event_date"])
            )
            for row in existing_rows
        }

        new_events = []

        for fir in fir_rows:

            fir_id = fir["id"]

            # Event 1: FIR registration.
            registration_date = to_datetime(
                fir.get("created_at")
            )

            event = add_event(
                events_table,
                existing,
                fir_id,
                "DERIVED_FIR_REGISTERED",
                "FIR Registration (Derived)",
                (
                    "System-derived event based on the existing FIR "
                    "created_at field. This is not an independently "
                    "recorded investigation action."
                ),
                registration_date
            )

            if event:
                new_events.append(event)
            else:
                skipped_count += 1

            # Event 2: Incident recorded.
            incident_date = fir.get("incident_date")

            if incident_date is not None:
                incident_datetime = to_datetime(incident_date)

                incident_time = fir.get("incident_time")

                if incident_datetime and incident_time is not None:
                    if isinstance(incident_time, time):
                        incident_datetime = datetime.combine(
                            incident_datetime.date(),
                            incident_time
                        )
                    elif isinstance(incident_time, str):
                        try:
                            parsed_time = datetime.strptime(
                                incident_time.strip(),
                                "%H:%M:%S"
                            ).time()
                            incident_datetime = datetime.combine(
                                incident_datetime.date(),
                                parsed_time
                            )
                        except ValueError:
                            pass

                event = add_event(
                    events_table,
                    existing,
                    fir_id,
                    "DERIVED_INCIDENT_RECORDED",
                    "Incident Date Recorded (Derived)",
                    (
                        "System-derived from the existing FIR "
                        "incident_date field. This represents the "
                        "recorded incident date, not a verified "
                        "investigation action."
                    ),
                    incident_datetime
                )

                if event:
                    new_events.append(event)
                else:
                    skipped_count += 1

            # Event 3: Officer assignment, only when recorded.
            if (
                "assigned_to" in fir
                and fir.get("assigned_to") is not None
                and "assigned_at" in fir
                and fir.get("assigned_at") is not None
            ):
                assignment_date = to_datetime(
                    fir.get("assigned_at")
                )

                event = add_event(
                    events_table,
                    existing,
                    fir_id,
                    "DERIVED_OFFICER_ASSIGNED",
                    "Officer Assignment (Derived)",
                    (
                        "System-derived from the existing FIR "
                        "assigned_to and assigned_at fields. "
                        "This records assignment only; it does not "
                        "claim that investigation activity occurred."
                    ),
                    assignment_date
                )

                if event:
                    new_events.append(event)
                else:
                    skipped_count += 1

        # Insert only into investigation_events.
        if new_events:
            connection.execute(
                insert(events_table),
                new_events
            )

        inserted_count = len(new_events)

    print("\n========== POPULATION SUMMARY ==========")
    print(f"FIRs selected       : {len(fir_rows)}")
    print(f"Events inserted     : {inserted_count}")
    print(f"Events skipped      : {skipped_count}")
    print("FIR table modified  : NO")
    print("========================================")


if __name__ == "__main__":
    try:
        populate_events()
    except Exception as error:
        print("\nERROR:", error)
        raise
