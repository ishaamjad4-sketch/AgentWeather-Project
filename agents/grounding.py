"""Reject generated text that contradicts the forecast or the alert rules."""
import json
import re

AUDIENCES = ("general public", "sensitive groups", "outdoor workers")
ALERT_TERMS = {
    "air_quality": ("air quality", "aqi"), "uv": ("uv", "ultraviolet", "sun"),
    "heat": ("heat", "hot"), "cold": ("cold", "freez"), "humidity": ("humid",),
    "rain": ("rain",), "wind": ("wind",),
}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_NO_WARNING = re.compile(r"\bno\b[^.]{0,40}\b(alerts?|warnings?)\b", re.IGNORECASE)


def _allowed_numbers(summary: dict) -> set[float]:
    text = json.dumps(summary, ensure_ascii=False)
    allowed = {24.0}
    for token in _NUMBER.findall(text):
        value = float(token)
        allowed.update({value, float(round(value)), round(value, 1)})
    for key in ("rain_probability",):
        for value in (summary.get(key) or {}).values():
            allowed.update({value * 100, float(round(value * 100))})
    return allowed


def check_report(text: str, summary: dict) -> str | None:
    """Return why a report is unusable, or None. This cannot detect every error."""
    lowered = text.lower()
    if summary["alerts"] and _NO_WARNING.search(text):
        return "denies active alerts"
    for alert in summary["alerts"]:
        terms = ALERT_TERMS.get(alert["code"], (alert["code"],))
        if not any(re.search(rf"\b{re.escape(term)}", lowered) for term in terms):
            return f"omits {alert['code']} alert"
    allowed = _allowed_numbers(summary)
    unknown = [n for n in _NUMBER.findall(text) if float(n) not in allowed]
    if unknown:
        return f"unsupported number {unknown[0]}"
    return None


def parse_advice(text: str, codes: list[str]) -> dict:
    """Parse audience advice as JSON. Raise ValueError when it is unusable."""
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1]) if 0 <= start < end else None
    if not isinstance(data, dict):
        raise ValueError("advice is not a JSON object")
    advice = {}
    for code in codes:
        item = data.get(code)
        if not isinstance(item, dict):
            raise ValueError(f"advice missing for {code}")
        for audience in AUDIENCES:
            line = item.get(audience)
            if not isinstance(line, str) or not 10 <= len(line.strip()) <= 240 or _NUMBER.search(line):
                raise ValueError(f"invalid {audience} advice for {code}")
        advice[code] = {audience: item[audience].strip() for audience in AUDIENCES}
    return advice
