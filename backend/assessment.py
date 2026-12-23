import re

from ml.features import normalize

RULES = {
    "Credential request": r"\b(?:send|share|provide|enter|reply with|confirm)\s+(?:(?:me|us|your|the|a)\s+){0,3}(?:o[. -]?t[. -]?p|password|pin|verification code)\b",
    "Urgency or pressure": r"\b(?:immediately|act now|final warning|within \d+ (?:minutes|hours)|account (?:will be )?(?:locked|suspended))\b",
    "Prize solicitation": r"\b(?:claim your (?:prize|reward)|(?:won|win) (?:the |a )?(?:lottery|prize))\b",
    "Advance payment": r"\b(?:registration fee|pay upfront|processing fee|gift cards?|wire transfer)\b",
    "Investment promise": r"\b(?:guaranteed returns?|double your money|risk.free profit)\b",
    "Job offer language": r"\b(?:work from home|job offer|remote position)\b",
    "Impersonation language": r"\b(?:official support team|bank security team|government department)\b",
    "Personal information request": r"\b(?:send|share|provide|enter)\s+(?:your\s+)?(?:social security number|bank details|card number|passport number)\b",
}


def indicators(text: str) -> list[dict[str, str]]:
    normalized = normalize(text)
    output = []
    for name, pattern in RULES.items():
        for match in list(re.finditer(pattern, normalized))[:3]:
            if re.search(r"(?:never|do not|don't|must not)\b[^.!?]{0,30}$", normalized[:match.start()]):
                continue
            output.append({"label": name, "match": match.group(), "source": "rule"})
    return output


def language_supported(text: str) -> bool:
    letters = [char for char in normalize(text) if char.isalpha()]
    return bool(letters) and sum(char.isascii() for char in letters) / len(letters) >= 0.75


def aggregate(probabilities: list[float], review: float = 0.35, high: float = 0.75) -> dict:
    if not probabilities:
        return {"score": None, "level": "unavailable", "method": "unavailable", "uncertainty": "No applicable model result."}
    score = max(probabilities)
    conflict = len(probabilities) > 1 and min(probabilities) <= min(review, 0.25) and score >= high
    level = "review" if conflict or review <= score < high else "high" if score >= high else "low"
    return {
        "score": round(score, 4),
        "level": level,
        "method": "max signal heuristic" if len(probabilities) > 1 else "calibrated benchmark estimate",
        "thresholds": {"review": review, "high": high},
        "uncertainty": "Model signals disagree." if conflict else "Benchmark performance may not transfer to this input.",
    }
