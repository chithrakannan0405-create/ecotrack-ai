"""Smart Priority Engine calculating waste collection urgency.

Weights:
- Overflow percentage: 50%
- Waiting time:        30%
- Repeated reports:    20%
"""

from datetime import datetime, timezone
import re
from typing import Any, Optional

OVERFLOW_WEIGHT = 0.50
WAITING_WEIGHT = 0.30
REPEAT_WEIGHT = 0.20

SLA_MAX_HOURS = 72.0
REPEAT_REPORT_CAP = 3

OVERFLOW_LEVEL_DEFAULTS = {
    "low": 25,
    "medium": 50,
    "high": 75,
    "critical": 95,
}


def normalize_location(location: str) -> str:
    """Normalize a location string for consistent repeated-report grouping."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (location or "").strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def resolve_overflow_percentage(
    overflow_level: Optional[str], overflow_percentage: Optional[Any]
) -> tuple[str, int]:
    """Validate and resolve overflow_level and integer overflow_percentage (0-100)."""
    if overflow_percentage is not None and str(overflow_percentage).strip() != "":
        try:
            pct = int(round(float(overflow_percentage)))
        except (TypeError, ValueError) as exc:
            raise ValueError("Overflow percentage must be a number between 0 and 100.") from exc
        if pct < 0 or pct > 100:
            raise ValueError("Overflow percentage must be between 0 and 100.")
        if pct >= 90:
            level = "critical"
        elif pct >= 70:
            level = "high"
        elif pct >= 40:
            level = "medium"
        else:
            level = "low"
        return level, pct

    level_key = (overflow_level or "medium").strip().lower()
    if level_key not in OVERFLOW_LEVEL_DEFAULTS:
        raise ValueError("Overflow level must be one of: low, medium, high, critical.")
    return level_key, OVERFLOW_LEVEL_DEFAULTS[level_key]


def parse_timestamp(ts: Any) -> datetime:
    """Parse a DB datetime or ISO string into a timezone-aware UTC datetime."""
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            return ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    if isinstance(ts, str):
        normalized = ts.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def calculate_priority(
    overflow_percentage: int,
    created_at: Any,
    repeat_count: int = 0,
    reference_time: Optional[datetime] = None,
) -> dict:
    """Compute priority score (0-100), level (low/medium/high), and human-readable explanation."""
    pct = max(0, min(100, int(overflow_percentage)))
    now = reference_time or datetime.now(timezone.utc)
    created_dt = parse_timestamp(created_at)
    hours_waiting = max(0.0, (now - created_dt).total_seconds() / 3600.0)
    capped_repeats = max(0, int(repeat_count))

    overflow_normalized = float(pct)
    waiting_normalized = min(hours_waiting / SLA_MAX_HOURS, 1.0) * 100.0
    repeat_normalized = min(capped_repeats / REPEAT_REPORT_CAP, 1.0) * 100.0

    overflow_contribution = round(overflow_normalized * OVERFLOW_WEIGHT, 2)
    waiting_contribution = round(waiting_normalized * WAITING_WEIGHT, 2)
    repeat_contribution = round(repeat_normalized * REPEAT_WEIGHT, 2)

    score = round(overflow_contribution + waiting_contribution + repeat_contribution, 2)
    score = min(100.0, max(0.0, score))

    if score >= 70.0:
        level = "high"
    elif score >= 40.0:
        level = "medium"
    else:
        level = "low"

    explanation = (
        f"Overflow {pct}% ({overflow_contribution:.1f} pts, 50% wt) + "
        f"Waiting {hours_waiting:.1f}h ({waiting_contribution:.1f} pts, 30% wt) + "
        f"{capped_repeats} repeated report(s) ({repeat_contribution:.1f} pts, 20% wt) = "
        f"{score:.1f}/100 ({level.capitalize()})"
    )

    return {
        "priority_score": score,
        "priority_level": level,
        "priority_explanation": explanation,
        "breakdown": {
            "overflow_percentage": pct,
            "overflow_weight": OVERFLOW_WEIGHT,
            "overflow_points": overflow_contribution,
            "hours_waiting": round(hours_waiting, 2),
            "waiting_weight": WAITING_WEIGHT,
            "waiting_points": waiting_contribution,
            "repeat_count": capped_repeats,
            "repeat_weight": REPEAT_WEIGHT,
            "repeat_points": repeat_contribution,
        },
    }
