
from datetime import datetime, timedelta, time

from backend.app.database import SessionLocal
from backend.app.models.fir import FIR
from backend.app.models.court import (
    CourtCase,
    CourtCaseFIR,
    CourtHearing,
    CourtAttendance,
    CourtCaseHistory,
)


def create_sample_data():
    db = SessionLocal()

    try:
        # Prevent duplicate demo cases.
        existing_numbers = {
            row[0]
            for row in db.query(CourtCase.case_number).all()
        }

        mapped_fir_ids = {
            row[0]
            for row in db.query(CourtCaseFIR.fir_id).all()
        }

        firs = (
            db.query(FIR)
            .filter(FIR.id.notin_(mapped_fir_ids))
            .order_by(FIR.id.asc())
            .all()
        )

        selected_firs = [
            fir for fir in firs
            if f"DEMO-CC-{fir.id}" not in existing_numbers
        ][:10]

        if len(selected_firs) < 10:
            print(
                f"Only {len(selected_firs)} eligible FIRs available. "
                "At least 10 unlinked FIRs are required."
            )
            return

        now = datetime.now()

        created_cases = 0
        created_hearings = 0
        created_attendance = 0
        created_history = 0

        for index, fir in enumerate(selected_firs, start=1):

            case_number = f"DEMO-CC-{fir.id}"

            # -------------------------------
            # COURT CASE
            # -------------------------------

            court_case = CourtCase(
                case_number=case_number,
                case_title=f"Court Proceedings - {fir.title}",
                court_name="District and Sessions Court, Pune",
                court_type="DISTRICT_COURT",
                court_district=fir.district or "Pune",
                court_state=fir.state or "Maharashtra",
                courtroom_number=f"Courtroom {(index % 10) + 1}",
                judge_name=f"Presiding Judge {index}",
                prosecutor_name=f"Public Prosecutor {index}",
                filing_date=(now - timedelta(days=30 + index)).date(),
                case_status="UNDER_TRIAL",
                final_outcome="NOT_DECIDED",
                remarks="Demonstration record only. Not a genuine court case.",
                station_id=fir.station_id,
                created_by=fir.registered_by,
                updated_by=fir.registered_by,
            )

            db.add(court_case)
            db.flush()

            created_cases += 1

            # -------------------------------
            # FIR MAPPING
            # -------------------------------

            db.add(
                CourtCaseFIR(
                    court_case_id=court_case.id,
                    fir_id=fir.id,
                    added_by=fir.registered_by,
                )
            )

            # -------------------------------
            # TWO HEARINGS
            # -------------------------------

            hearing_dates = [
                now - timedelta(days=10 + index),
                now + timedelta(days=10 + index),
            ]

            for hearing_index, hearing_datetime in enumerate(
                hearing_dates,
                start=1,
            ):

                past_hearing = hearing_datetime < now

                hearing = CourtHearing(
                    court_case_id=court_case.id,
                    hearing_number=hearing_index,
                    hearing_date=hearing_datetime.date(),
                    hearing_time=time(11, 0),
                    courtroom_number=court_case.courtroom_number,
                    hearing_purpose=(
                        "Initial hearing"
                        if hearing_index == 1
                        else "Further proceedings"
                    ),
                    hearing_status=(
                        "COMPLETED"
                        if past_hearing
                        else "SCHEDULED"
                    ),
                    hearing_outcome=(
                        "Proceedings recorded for demonstration"
                        if past_hearing
                        else None
                    ),
                    next_hearing_date=(
                        hearing_dates[1].date()
                        if past_hearing
                        else None
                    ),
                    presiding_judge=court_case.judge_name,
                    remarks="Sample hearing record.",
                    created_by=fir.registered_by,
                    updated_by=fir.registered_by,
                )

                db.add(hearing)
                db.flush()

                created_hearings += 1

                # -------------------------------
                # ATTENDANCE
                # -------------------------------

                participants = [
                    {
                        "type": "OFFICER",
                        "name": "Investigating Officer",
                        "user_id": fir.registered_by,
                    },
                    {
                        "type": "WITNESS",
                        "name": "Court Witness",
                        "user_id": None,
                    },
                ]

                for participant in participants:

                    db.add(
                        CourtAttendance(
                            court_case_id=court_case.id,
                            hearing_id=hearing.id,
                            participant_type=participant["type"],
                            user_id=participant["user_id"],
                            participant_name=participant["name"],
                            attendance_status="PRESENT",
                            summons_status="NOT_REQUIRED",
                            remarks="Sample attendance record.",
                            recorded_by=fir.registered_by,
                        )
                    )

                    created_attendance += 1

            # -------------------------------
            # CASE HISTORY
            # -------------------------------

            db.add(
                CourtCaseHistory(
                    court_case_id=court_case.id,
                    action_type="SAMPLE_CASE_CREATED",
                    description=(
                        f"Demonstration Court Case created "
                        f"and linked with FIR {fir.fir_number}."
                    ),
                    previous_values=None,
                    new_values={
                        "case_number": case_number,
                        "fir_id": fir.id,
                        "station_id": fir.station_id,
                        "sample_data": True,
                    },
                    performed_by=fir.registered_by,
                    performed_at=now,
                )
            )

            created_history += 1

        db.commit()

        print("\n========== SUCCESS ==========")
        print(f"Court Cases     : {created_cases}")
        print(f"FIR Mappings    : {created_cases}")
        print(f"Hearings        : {created_hearings}")
        print(f"Attendance      : {created_attendance}")
        print(f"History         : {created_history}")
        print("=============================")

    except Exception as error:
        db.rollback()
        print("\nInsertion failed. Database changes rolled back.")
        print("Error:", error)
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_sample_data()
