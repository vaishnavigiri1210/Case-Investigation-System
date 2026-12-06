

import json
import sys

from backend.app.database import SessionLocal
from backend.app.models.case_link import CaseLink
from backend.app.services.linking_service import compare_firs


def main():
    db = SessionLocal()

    updated = 0
    math_missing = 0
    ml_missing = 0

    try:
        links = (
            db.query(CaseLink)
            .order_by(CaseLink.id.asc())
            .all()
        )

        print(f"Existing case links found: {len(links)}")

        for index, link in enumerate(links, start=1):

            # Recalculate scores using the existing FIR records.
            result = compare_firs(
                db,
                int(link.fir_id_1),
                int(link.fir_id_2)
            )

            math_score = result.get("math_score")
            ml_score = result.get("ml_score")
            model_version = result.get("ml_model_version")

            # Preserve existing explanation data.
            try:
                explanation = json.loads(
                    link.explanation or "{}"
                )
                if not isinstance(explanation, dict):
                    explanation = {}
            except (json.JSONDecodeError, TypeError):
                explanation = {}

            explanation.update(
                result.get("explanation") or {}
            )

            explanation["human_review_required"] = True

            # Update Maths Score only when sufficient data exists.
            if math_score is not None:
                link.math_score = round(float(math_score), 4)
            else:
                math_missing += 1

            # Update ML Score only when the model returns a prediction.
            if ml_score is not None:
                link.ml_score = round(float(ml_score), 4)
                link.ml_model_version = model_version
            else:
                ml_missing += 1

            # Calculate combined score only when both scores exist.
            if math_score is not None and ml_score is not None:
                link.final_review_score = round(
                    0.60 * float(math_score)
                    + 0.40 * float(ml_score),
                    4
                )
            else:
                link.final_review_score = None

            link.explanation = json.dumps(
                explanation,
                ensure_ascii=False,
                default=str
            )

            updated += 1

            if index % 50 == 0:
                print(f"Processed {index}/{len(links)} links")

        db.commit()

        print("\nSCORE BACKFILL COMPLETED")
        print(f"Total links processed: {updated}")
        print(f"Math scores unavailable: {math_missing}")
        print(f"ML scores unavailable: {ml_missing}")

        print("\nExisting review statuses were preserved.")

    except Exception as error:
        db.rollback()
        print(f"\nBACKFILL FAILED: {error}")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(error, file=sys.stderr)
        sys.exit(1)
