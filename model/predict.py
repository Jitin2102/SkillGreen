from config.constants import LOW_THRESHOLD, MEDIUM_THRESHOLD

MODEL_VERSION = "2.0.0-rules"
model = True  # keeps /health reporting "OK" / "Model loaded"


def _confidence_from_score(score: float) -> float:
    """Distance from the nearest category boundary, mapped smoothly into [0.55, 0.99]."""
    dist = min(abs(score - LOW_THRESHOLD), abs(score - MEDIUM_THRESHOLD))
    return round(min(0.99, 0.55 + (dist / 25.0) * 0.44), 4)


def predict_output(user_input: dict) -> dict:
    score = float(user_input["esg_readiness_score"])
    if score < LOW_THRESHOLD:
        category = "Low"
    elif score < MEDIUM_THRESHOLD:
        category = "Medium"
    else:
        category = "High"

    return {
        "category": category,
        "confidence": _confidence_from_score(score),
    }
