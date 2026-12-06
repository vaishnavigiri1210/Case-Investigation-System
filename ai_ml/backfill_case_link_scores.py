
from __future__ import annotations

import logging
import time

from decimal import Decimal
from pathlib import Path
import sys

from sqlalchemy import text

# ---------------------------------------------------------
# PROJECT ROOT
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ---------------------------------------------------------
# PROJECT IMPORTS
# ---------------------------------------------------------

from ai_ml.features import get_database_engine
from ai_ml.models.predict import predict_pair


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

BATCH_SIZE = 50

SLEEP_SECONDS = 0.05

LOG_FILE = (
    PROJECT_ROOT
    / "ai_ml"
    / "backfill_case_link_scores.log"
)

# ---------------------------------------------------------
# LOGGING
# ---------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_FILE,
            encoding="utf-8",
        ),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# SCORE CALCULATION
# ---------------------------------------------------------

def calculate_final_score(
    math_score,
    ml_score,
):

    if math_score is None or ml_score is None:
        return None

    math_value = float(math_score)
    ml_value = float(ml_score)

    if not 0 <= math_value <= 1:
        raise ValueError(
            f"Invalid math score: {math_value}"
        )

    if not 0 <= ml_value <= 1:
        raise ValueError(
            f"Invalid ML score: {ml_value}"
        )

    return round(
        (0.60 * math_value)
        + (0.40 * ml_value),
        4,
    )


# ---------------------------------------------------------
# FETCH INCOMPLETE RECORDS
# ---------------------------------------------------------

def fetch_incomplete_records(engine):

    query = text("""
        SELECT
            id,
            fir_id_1,
            fir_id_2,
            math_score,
            ml_score,
            final_review_score,
            ml_model_version
        FROM case_links
        WHERE
            ml_score IS NULL
            OR final_review_score IS NULL
            OR ml_model_version IS NULL
        ORDER BY id ASC
    """)

    with engine.connect() as connection:

        return connection.execute(
            query
        ).mappings().all()


# ---------------------------------------------------------
# UPDATE ONE RECORD
# ---------------------------------------------------------

def update_record(
    engine,
    record,
):

    link_id = int(record["id"])

    fir_id_1 = int(record["fir_id_1"])

    fir_id_2 = int(record["fir_id_2"])

    if fir_id_1 == fir_id_2:

        raise ValueError(
            f"Invalid FIR pair in case_link {link_id}"
        )

    # -----------------------------------------------------
    # RUN ACTUAL ML PREDICTION
    # -----------------------------------------------------

    prediction = predict_pair(
        fir_id_1,
        fir_id_2,
    )

    contextual_ml = prediction["contextual_ml"]

    ml_score = round(
        float(contextual_ml["model_probability"]),
        4,
    )

    model_version = contextual_ml.get(
        "model_version"
    )

    if not model_version:

        raise ValueError(
            "Model version missing from prediction."
        )

    # -----------------------------------------------------
    # CALCULATE FINAL REVIEW SCORE
    # -----------------------------------------------------

    math_score = record["math_score"]

    final_score = calculate_final_score(
        math_score,
        ml_score,
    )

    # -----------------------------------------------------
    # UPDATE ONLY SCORE COLUMNS
    # -----------------------------------------------------

    update_query = text("""
        UPDATE case_links
        SET
            ml_score = :ml_score,
            final_review_score = :final_score,
            ml_model_version = :model_version
        WHERE
            id = :link_id
            AND (
                ml_score IS NULL
                OR final_review_score IS NULL
                OR ml_model_version IS NULL
            )
    """)

    with engine.begin() as connection:

        result = connection.execute(
            update_query,
            {
                "ml_score": ml_score,
                "final_score": final_score,
                "model_version": str(model_version),
                "link_id": link_id,
            },
        )

    return {
        "link_id": link_id,
        "fir_id_1": fir_id_1,
        "fir_id_2": fir_id_2,
        "ml_score": ml_score,
        "final_review_score": final_score,
        "model_version": model_version,
        "updated": result.rowcount > 0,
    }


# ---------------------------------------------------------
# MAIN BACKFILL
# ---------------------------------------------------------

def run_backfill():

    engine = get_database_engine()

    processed = 0
    updated = 0
    skipped = 0
    failed = 0
    missing_math = 0

    try:

        logger.info("=" * 60)
        logger.info("CASE LINK ML SCORE BACKFILL STARTED")
        logger.info("=" * 60)

        records = fetch_incomplete_records(engine)

        total = len(records)

        logger.info(
            "Incomplete records found: %s",
            total,
        )

        if total == 0:

            logger.info(
                "All records already have complete scores."
            )

            return

        for start in range(
            0,
            total,
            BATCH_SIZE,
        ):

            batch = records[
                start:start + BATCH_SIZE
            ]

            logger.info(
                "Processing batch %s / %s",
                (start // BATCH_SIZE) + 1,
                (total + BATCH_SIZE - 1) // BATCH_SIZE,
            )

            for record in batch:

                processed += 1

                try:

                    result = update_record(
                        engine,
                        record,
                    )

                    if result["updated"]:

                        updated += 1

                        if result["final_review_score"] is None:
                            missing_math += 1

                        logger.info(
                            "UPDATED | Link=%s | FIR=%s,%s | "
                            "Math=%s | ML=%s | Final=%s | Version=%s",
                            result["link_id"],
                            result["fir_id_1"],
                            result["fir_id_2"],
                            record["math_score"],
                            result["ml_score"],
                            result["final_review_score"],
                            result["model_version"],
                        )

                    else:

                        skipped += 1

                        logger.info(
                            "SKIPPED | Link=%s | Already updated by another process",
                            record["id"],
                        )

                except Exception:

                    failed += 1

                    logger.exception(
                        "FAILED | Link=%s | FIR=%s,%s",
                        record["id"],
                        record["fir_id_1"],
                        record["fir_id_2"],
                    )

                if processed % 25 == 0:

                    logger.info(
                        "PROGRESS | Processed=%s/%s | Updated=%s | "
                        "Failed=%s | Skipped=%s",
                        processed,
                        total,
                        updated,
                        failed,
                        skipped,
                    )

                time.sleep(
                    SLEEP_SECONDS
                )

        logger.info("=" * 60)
        logger.info("BACKFILL COMPLETED")
        logger.info("Total incomplete records found: %s", total)
        logger.info("Processed: %s", processed)
        logger.info("Successfully updated: %s", updated)
        logger.info("Skipped: %s", skipped)
        logger.info("Failed: %s", failed)
        logger.info(
            "Updated records with missing Math Score: %s",
            missing_math,
        )
        logger.info("=" * 60)

    finally:

        engine.dispose()


# ---------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------

if __name__ == "__main__":

    run_backfill()
