
from types import SimpleNamespace

from ai_ml.preprocessing.feature_extraction import (
    FEATURE_COLUMNS,
    extract_pair_features,
)

from ai_ml.models.predict import (
    load_model,
    predict_pair_features,
    check_model_ready,
)


def make_test_fir(
    person_name,
    vehicle_number,
    city,
    modus,
    description,
):
    person = SimpleNamespace(
        full_name=person_name,
        alias_name=None,
    )

    person_relation = SimpleNamespace(
        person=person,
        person_role="SUSPECT",
    )

    vehicle = SimpleNamespace(
        registration_number=vehicle_number,
    )

    vehicle_relation = SimpleNamespace(
        vehicle=vehicle,
    )

    evidence = SimpleNamespace(
        file_hash=None,
        evidence_title="CCTV Footage",
    )

    return SimpleNamespace(
        fir_persons=[person_relation],
        fir_vehicles=[vehicle_relation],
        evidence_records=[evidence],
        incident_location="Main Road",
        city=city,
        district="Pune",
        modus_operandi=modus,
        incident_type="THEFT",
        crime_category="PROPERTY",
        description=description,
        incident_date=None,
        incident_time=None,
    )


def main():

    print("=" * 60)
    print("POLICE CASE SYSTEM - ML INTEGRATION CHECK")
    print("=" * 60)

    print("\n[1/5] Checking feature extractor...")

    fir_1 = make_test_fir(
        "Test Person A",
        "MH12AB1234",
        "Pune",
        "lock breaking and night entry",
        "Vehicle used during night theft",
    )

    fir_2 = make_test_fir(
        "Test Person A",
        "MH12AB1234",
        "Pune",
        "lock breaking and night entry",
        "Vehicle used during night theft",
    )

    features = extract_pair_features(
        fir_1,
        fir_2,
    )

    if len(features) != 16:
        raise AssertionError(
            f"Expected 16 features, got {len(features)}"
        )

    if list(features.keys()) != FEATURE_COLUMNS:
        raise AssertionError(
            "Feature order does not match FEATURE_COLUMNS."
        )

    print("PASS: Exactly 16 features extracted.")

    print("\n[2/5] Checking saved model...")

    package = load_model()

    print("PASS: Saved model loaded.")
    print("Model:", package["model_name"])
    print("Version:", package["model_version"])

    print("\n[3/5] Checking feature compatibility...")

    if package["feature_columns"] != FEATURE_COLUMNS:
        raise AssertionError(
            "Training and prediction features do not match."
        )

    print("PASS: Feature columns match.")

    print("\n[4/5] Checking prediction...")

    prediction = predict_pair_features(
        features
    )

    required = [
        "predicted_class",
        "ml_score",
        "model_version",
        "human_review_required",
    ]

    for field in required:
        if field not in prediction:
            raise AssertionError(
                f"Prediction response missing: {field}"
            )

    if not 0.0 <= prediction["ml_score"] <= 1.0:
        raise AssertionError(
            "ML score is outside the 0 to 1 range."
        )

    print("PASS: Prediction generated.")
    print("Predicted class:", prediction["predicted_class"])
    print("ML score:", prediction["ml_score"])
    print("Model version:", prediction["model_version"])

    print("\n[5/5] Checking model readiness...")

    readiness = check_model_ready()

    if not readiness["ready"]:
        raise AssertionError(
            readiness.get("error", "Model is not ready.")
        )

    print("PASS: Model is ready.")

    print("\n" + "=" * 60)
    print("ALL ML INTEGRATION CHECKS PASSED")
    print("=" * 60)


if __name__ == "__main__":
    main()
