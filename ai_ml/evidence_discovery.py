
"""
Evidence Discovery Engine
Police Case Linking and Cross-Station Investigation System

Features:
1. Metadata similarity using TF-IDF and cosine similarity.
2. Metadata fallback using SequenceMatcher.
3. Weighted location, crime type, evidence type and date similarity.
4. Image similarity using OpenCV ORB descriptors.
5. Video similarity using sampled video frames.
6. Combined metadata + visual similarity ranking.

IMPORTANT:
- Scores are heuristic similarity scores, NOT probabilities.
- This module only generates candidate suggestions.
- It never automatically links FIRs.
- It never approves or shares evidence.
- Human review is mandatory.
"""

import os
import re
from datetime import datetime, date
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------
# OPTIONAL DEPENDENCIES
# ---------------------------------------------------------

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    np = None
    NUMPY_AVAILABLE = False

try:
    import cv2 # type: ignore
    OPENCV_AVAILABLE = True
except ImportError:
    cv2 = None
    OPENCV_AVAILABLE = False

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    SKLEARN_AVAILABLE = True

except ImportError:
    TfidfVectorizer = None
    cosine_similarity = None
    SKLEARN_AVAILABLE = False


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

METADATA_WEIGHT = 0.60
MEDIA_WEIGHT = 0.40

HIGH_SIMILARITY_THRESHOLD = 75
REVIEW_THRESHOLD = 45

MAX_VIDEO_FRAMES = 8
MAX_IMAGE_DIMENSION = 900
ORB_FEATURE_COUNT = 1200

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp",
    ".webp", ".tiff", ".tif"
}

VIDEO_EXTENSIONS = {
    ".mp4", ".avi", ".mov", ".mkv",
    ".mpeg", ".mpg", ".wmv", ".webm"
}


# ---------------------------------------------------------
# BASIC HELPERS
# ---------------------------------------------------------

def _get_value(data: Dict, *keys, default=None):
    """Return the first available non-empty dictionary value."""

    if not isinstance(data, dict):
        return default

    for key in keys:

        value = data.get(key)

        if value is not None and value != "":
            return value

    return default


def _clean_text(value: Any) -> str:
    """Normalize text for comparison."""

    if value is None:
        return ""

    if isinstance(value, (list, tuple, set)):
        value = " ".join(
            str(item)
            for item in value
            if item is not None
        )

    text = str(value).lower()

    text = re.sub(
        r"[^a-z0-9\s]",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def _metadata_document(record: Dict) -> str:
    """Build searchable metadata document."""

    fields = [
        "evidence_title",
        "title",
        "description",
        "crime_type",
        "case_type",
        "offence_type",
        "location",
        "incident_location",
        "vehicle_details",
        "object_details",
        "keywords",
        "tags",
    ]

    values = []

    for field in fields:

        value = record.get(field)

        if value is not None:
            values.append(str(value))

    return _clean_text(" ".join(values))


def _token_similarity(text_a: str, text_b: str) -> float:
    """Fallback token similarity."""

    if not text_a or not text_b:
        return 0.0

    tokens_a = set(text_a.split())
    tokens_b = set(text_b.split())

    if not tokens_a or not tokens_b:
        return 0.0

    intersection = len(tokens_a.intersection(tokens_b))
    union = len(tokens_a.union(tokens_b))

    jaccard = intersection / union if union else 0

    sequence = SequenceMatcher(
        None,
        text_a,
        text_b
    ).ratio()

    return round(
        (jaccard * 0.65 + sequence * 0.35),
        4
    )


# ---------------------------------------------------------
# TEXT SIMILARITY
# ---------------------------------------------------------

def _calculate_text_scores(
    query: Dict,
    candidates: List[Dict]
) -> List[float]:

    query_text = _metadata_document(query)

    candidate_texts = [
        _metadata_document(item)
        for item in candidates
    ]

    if not query_text:
        return [0.0] * len(candidates)

    if SKLEARN_AVAILABLE:

        documents = [
            query_text,
            *candidate_texts
        ]

        try:

            vectorizer = TfidfVectorizer(
                stop_words="english",
                ngram_range=(1, 2),
                max_features=5000
            )

            matrix = vectorizer.fit_transform(documents)

            scores = cosine_similarity(
                matrix[0:1],
                matrix[1:]
            )[0]

            return [
                round(float(score), 4)
                for score in scores
            ]

        except ValueError:
            pass

        except Exception:
            pass

    return [
        _token_similarity(query_text, text)
        for text in candidate_texts
    ]


# ---------------------------------------------------------
# LOCATION SIMILARITY
# ---------------------------------------------------------

def _location_similarity(
    query: Dict,
    candidate: Dict
) -> Optional[float]:

    location_a = _clean_text(
        _get_value(
            query,
            "location",
            "incident_location"
        )
    )

    location_b = _clean_text(
        _get_value(
            candidate,
            "location",
            "incident_location"
        )
    )

    if not location_a or not location_b:
        return None

    if location_a == location_b:
        return 1.0

    return _token_similarity(
        location_a,
        location_b
    )


# ---------------------------------------------------------
# CATEGORY SIMILARITY
# ---------------------------------------------------------

def _category_similarity(
    query: Dict,
    candidate: Dict,
    fields: Tuple[str, ...]
) -> Optional[float]:

    value_a = _clean_text(
        _get_value(query, *fields)
    )

    value_b = _clean_text(
        _get_value(candidate, *fields)
    )

    if not value_a or not value_b:
        return None

    if value_a == value_b:
        return 1.0

    return _token_similarity(
        value_a,
        value_b
    )


# ---------------------------------------------------------
# DATE SIMILARITY
# ---------------------------------------------------------

def _parse_date(value) -> Optional[datetime]:

    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return datetime.combine(
            value,
            datetime.min.time()
        )

    if isinstance(value, str):

        value = value.strip()

        formats = [
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%Y/%m/%d",
        ]

        for fmt in formats:

            try:
                return datetime.strptime(
                    value,
                    fmt
                )

            except ValueError:
                continue

        try:
            return datetime.fromisoformat(value)

        except ValueError:
            return None

    return None


def _date_similarity(
    query: Dict,
    candidate: Dict
) -> Optional[float]:

    date_a = _parse_date(
        _get_value(
            query,
            "incident_date",
            "event_date",
            "date"
        )
    )

    date_b = _parse_date(
        _get_value(
            candidate,
            "incident_date",
            "event_date",
            "date"
        )
    )

    if date_a is None or date_b is None:
        return None

    difference = abs(
        (date_a - date_b).total_seconds()
    ) / 86400

    if difference <= 1:
        return 1.0

    if difference <= 7:
        return 0.90

    if difference <= 30:
        return 0.75

    if difference <= 90:
        return 0.50

    if difference <= 180:
        return 0.25

    return 0.0


# ---------------------------------------------------------
# WEIGHTED METADATA SCORE
# ---------------------------------------------------------

def _calculate_metadata_score(
    query: Dict,
    candidate: Dict,
    text_score: float
) -> Tuple[Optional[float], List[str]]:

    features = [

        (
            "Description/title similarity",
            text_score,
            0.55
        ),

        (
            "Location similarity",
            _location_similarity(
                query,
                candidate
            ),
            0.20
        ),

        (
            "Crime type",
            _category_similarity(
                query,
                candidate,
                (
                    "crime_type",
                    "case_type",
                    "offence_type"
                )
            ),
            0.15
        ),

        (
            "Evidence type",
            _category_similarity(
                query,
                candidate,
                (
                    "evidence_type",
                    "type"
                )
            ),
            0.05
        ),

        (
            "Incident date",
            _date_similarity(
                query,
                candidate
            ),
            0.05
        ),
    ]

    weighted_total = 0.0
    total_weight = 0.0

    reasons = []

    for name, score, weight in features:

        # Missing information is excluded.
        # It is NOT treated as a mismatch.

        if score is None:
            continue

        weighted_total += score * weight
        total_weight += weight

        if score >= 0.50:
            reasons.append(name)

    if total_weight == 0:
        return None, reasons

    final_score = (
        weighted_total / total_weight
    )

    return round(final_score * 100, 2), reasons


# ---------------------------------------------------------
# IMAGE AND VIDEO FRAME EXTRACTION
# ---------------------------------------------------------

def _resize_frame(frame):

    if not OPENCV_AVAILABLE or frame is None:
        return None

    height, width = frame.shape[:2]

    largest = max(height, width)

    if largest <= MAX_IMAGE_DIMENSION:
        return frame

    scale = MAX_IMAGE_DIMENSION / largest

    new_width = max(
        1,
        int(width * scale)
    )

    new_height = max(
        1,
        int(height * scale)
    )

    return cv2.resize(
        frame,
        (new_width, new_height),
        interpolation=cv2.INTER_AREA
    )


def _load_media_frames(
    file_path: Optional[str]
) -> List[Any]:

    if not OPENCV_AVAILABLE:
        return []

    if not file_path:
        return []

    if not os.path.isfile(file_path):
        return []

    extension = os.path.splitext(
        file_path
    )[1].lower()

    # IMAGE

    if extension in IMAGE_EXTENSIONS:

        image = cv2.imread(file_path)

        if image is None:
            return []

        image = _resize_frame(image)

        return (
            [image]
            if image is not None
            else []
        )

    # VIDEO

    if extension in VIDEO_EXTENSIONS:

        capture = cv2.VideoCapture(
            file_path
        )

        if not capture.isOpened():

            capture.release()
            return []

        try:

            total_frames = int(
                capture.get(
                    cv2.CAP_PROP_FRAME_COUNT
                )
            )

            if total_frames <= 0:
                return []

            frame_indexes = np.linspace(
                0,
                total_frames - 1,
                num=min(
                    MAX_VIDEO_FRAMES,
                    total_frames
                ),
                dtype=int
            )

            frames = []

            for frame_index in frame_indexes:

                capture.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    int(frame_index)
                )

                success, frame = capture.read()

                if not success or frame is None:
                    continue

                frame = _resize_frame(frame)

                if frame is not None:
                    frames.append(frame)

            return frames

        finally:
            capture.release()

    return []


# ---------------------------------------------------------
# ORB FEATURE EXTRACTION
# ---------------------------------------------------------

def _extract_orb_descriptors(frame):

    if not OPENCV_AVAILABLE or frame is None:
        return None

    try:

        gray = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2GRAY
        )

        orb = cv2.ORB_create(
            nfeatures=ORB_FEATURE_COUNT
        )

        keypoints, descriptors = (
            orb.detectAndCompute(
                gray,
                None
            )
        )

        if descriptors is None:
            return None

        if len(keypoints) < 2:
            return None

        return descriptors

    except Exception:
        return None


# ---------------------------------------------------------
# ORB DESCRIPTOR COMPARISON
# ---------------------------------------------------------

def _compare_descriptors(
    desc_a,
    desc_b
) -> Optional[float]:

    if not OPENCV_AVAILABLE:
        return None

    if desc_a is None or desc_b is None:
        return None

    if len(desc_a) < 2 or len(desc_b) < 2:
        return None

    try:

        matcher = cv2.BFMatcher(
            cv2.NORM_HAMMING,
            crossCheck=False
        )

        matches = matcher.knnMatch(
            desc_a,
            desc_b,
            k=2
        )

        good_matches = []

        for pair in matches:

            if len(pair) < 2:
                continue

            first, second = pair

            if first.distance < (
                0.75 * second.distance
            ):

                good_matches.append(first)

        denominator = min(
            len(desc_a),
            len(desc_b)
        )

        if denominator == 0:
            return None

        score = (
            len(good_matches) / denominator
        )

        return round(
            min(1.0, score),
            4
        )

    except Exception:
        return None


# ---------------------------------------------------------
# VISUAL SIMILARITY
# ---------------------------------------------------------

def _calculate_visual_similarity(
    query_path: Optional[str],
    candidate_path: Optional[str]
) -> Optional[float]:

    if not OPENCV_AVAILABLE or not NUMPY_AVAILABLE:
        return None

    query_frames = _load_media_frames(
        query_path
    )

    candidate_frames = _load_media_frames(
        candidate_path
    )

    if not query_frames or not candidate_frames:
        return None

    query_descriptors = [
        _extract_orb_descriptors(frame)
        for frame in query_frames
    ]

    candidate_descriptors = [
        _extract_orb_descriptors(frame)
        for frame in candidate_frames
    ]

    scores = []

    for query_desc in query_descriptors:

        if query_desc is None:
            continue

        for candidate_desc in candidate_descriptors:

            if candidate_desc is None:
                continue

            score = _compare_descriptors(
                query_desc,
                candidate_desc
            )

            if score is not None:
                scores.append(score)

    if not scores:
        return None

    scores.sort(reverse=True)

    strongest_scores = scores[:3]

    return round(
        (
            sum(strongest_scores)
            / len(strongest_scores)
        ) * 100,
        2
    )


# ---------------------------------------------------------
# SIMILARITY LABEL
# ---------------------------------------------------------

def _get_similarity_label(score: float) -> str:

    if score >= HIGH_SIMILARITY_THRESHOLD:
        return "HIGH_SIMILARITY"

    if score >= REVIEW_THRESHOLD:
        return "REVIEW_REQUIRED"

    return "LOW_SIMILARITY"


# ---------------------------------------------------------
# MAIN DISCOVERY ENGINE
# ---------------------------------------------------------

def discover_evidence_matches(
    query_evidence: Dict,
    candidate_evidence: List[Dict],
    top_k: int = 10,
    min_score: float = 0
) -> List[Dict]:
    """
    Find potentially related evidence records.

    Returns ranked candidates only.

    Expected query/candidate fields:

    evidence_id
    reference_number
    fir_id
    station_id / custodian_station_id
    evidence_title
    description
    evidence_type
    crime_type
    location
    incident_date
    file_path
    """

    if not isinstance(query_evidence, dict):
        raise ValueError(
            "query_evidence must be a dictionary."
        )

    if not isinstance(candidate_evidence, list):
        raise ValueError(
            "candidate_evidence must be a list."
        )

    top_k = max(
        1,
        min(int(top_k), 100)
    )

    min_score = max(
        0.0,
        min(float(min_score), 100.0)
    )

    if not candidate_evidence:
        return []

    text_scores = _calculate_text_scores(
        query_evidence,
        candidate_evidence
    )

    results = []

    for index, candidate in enumerate(
        candidate_evidence
    ):

        if not isinstance(candidate, dict):
            continue

        # Never compare evidence with itself.

        query_id = _get_value(
            query_evidence,
            "evidence_id",
            "id"
        )

        candidate_id = _get_value(
            candidate,
            "evidence_id",
            "id"
        )

        if (
            query_id is not None
            and candidate_id is not None
            and str(query_id) == str(candidate_id)
        ):
            continue

        metadata_score, reasons = (
            _calculate_metadata_score(
                query_evidence,
                candidate,
                text_scores[index]
            )
        )

        visual_score = (
            _calculate_visual_similarity(
                _get_value(
                    query_evidence,
                    "file_path"
                ),
                _get_value(
                    candidate,
                    "file_path"
                )
            )
        )

        # -------------------------------------------------
        # COMBINED SCORE
        # -------------------------------------------------

        if (
            metadata_score is not None
            and visual_score is not None
        ):

            combined_score = (
                metadata_score * METADATA_WEIGHT
                + visual_score * MEDIA_WEIGHT
            )

            reasons.append(
                "Visual feature similarity"
            )

        elif metadata_score is not None:

            combined_score = metadata_score

        elif visual_score is not None:

            combined_score = visual_score

            reasons.append(
                "Visual feature similarity"
            )

        else:
            continue

        combined_score = round(
            combined_score,
            2
        )

        if combined_score < min_score:
            continue

        # -------------------------------------------------
        # RESULT
        # -------------------------------------------------

        result = {

            "evidence_id": candidate_id,

            "reference_number": _get_value(
                candidate,
                "reference_number"
            ),

            "fir_id": _get_value(
                candidate,
                "fir_id"
            ),

            "station_id": _get_value(
                candidate,
                "custodian_station_id",
                "station_id"
            ),

            "evidence_title": _get_value(
                candidate,
                "evidence_title",
                "title",
                default="Untitled Evidence"
            ),

            "evidence_type": _get_value(
                candidate,
                "evidence_type",
                "type"
            ),

            "metadata_score": metadata_score,

            "visual_score": visual_score,

            "combined_score": combined_score,

            "similarity_label": (
                _get_similarity_label(
                    combined_score
                )
            ),

            "match_reasons": list(
                dict.fromkeys(reasons)
            ),

            "review_status": "PENDING_HUMAN_REVIEW",

            "warning": (
                "This is an algorithmic similarity suggestion, "
                "not proof of identity, guilt, or a confirmed "
                "relationship between FIRs. Human verification "
                "is mandatory."
            )
        }

        results.append(result)

    results.sort(
        key=lambda item: item["combined_score"],
        reverse=True
    )

    return results[:top_k]


# ---------------------------------------------------------
# DISCOVERY STATUS
# ---------------------------------------------------------

def get_discovery_status() -> Dict:

    return {

        "engine": "Evidence Discovery Engine",

        "metadata_matching": True,

        "text_algorithm": (
            "TF-IDF Cosine Similarity"
            if SKLEARN_AVAILABLE
            else "Token Jaccard + SequenceMatcher"
        ),

        "visual_matching": OPENCV_AVAILABLE,

        "visual_algorithm": (
            "OpenCV ORB Feature Matching"
            if OPENCV_AVAILABLE
            else "Unavailable"
        ),

        "numpy_available": NUMPY_AVAILABLE,

        "sklearn_available": SKLEARN_AVAILABLE,

        "opencv_available": OPENCV_AVAILABLE,

        "metadata_weight": METADATA_WEIGHT,

        "visual_weight": MEDIA_WEIGHT,

        "high_similarity_threshold": (
            HIGH_SIMILARITY_THRESHOLD
        ),

        "review_threshold": REVIEW_THRESHOLD,

        "automatic_fir_linking": False,

        "automatic_evidence_sharing": False,

        "human_review_required": True,

        "score_type": "Heuristic similarity score, not probability"
    }
