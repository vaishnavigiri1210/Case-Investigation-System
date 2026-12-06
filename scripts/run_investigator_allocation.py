
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.services.investigator_allocation import (
    run_investigator_allocation,
)


def main():
    parser = argparse.ArgumentParser(
        description="Strict Police Investigator Allocation"
    )

    parser.add_argument(
        "--user-id",
        type=int,
        required=True,
        help="Admin or Station Officer user ID",
    )

    parser.add_argument(
        "--strategy",
        choices=["BALANCED", "PRIORITY", "DEADLINE"],
        default="BALANCED",
    )

    parser.add_argument("--priority-weight", type=float, default=60)
    parser.add_argument("--deadline-weight", type=float, default=40)

    args = parser.parse_args()

    db_generator = get_db()
    db = next(db_generator)

    try:
        user = db.query(User).filter(
            User.id == args.user_id
        ).first()

        if user is None:
            raise ValueError("Optimizer user not found.")

        result = run_investigator_allocation(
            db=db,
            optimizer_user=user,
            priority_weight=args.priority_weight,
            deadline_weight=args.deadline_weight,
            strategy=args.strategy,
        )

        print("\n========== ALLOCATION RESULT ==========\n")
        print(json.dumps(result, indent=4, default=str))
        print("\n=======================================\n")

    except Exception as exc:
        db.rollback()
        print(f"\nALLOCATION FAILED: {exc}\n")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
