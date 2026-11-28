"""Idempotent seed helper for SQLite and MySQL databases."""

from datetime import datetime, timedelta, timezone
from app.auth import hash_password
from app.db import execute, query_one
from app.services.priority import calculate_priority, normalize_location


def _ts(hours_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")


def seed_sample_data() -> dict:
    """Insert sample users, waste reports, predictions, and collection logs if empty."""
    existing = query_one("SELECT COUNT(*) AS cnt FROM users")
    if existing and existing["cnt"] > 0:
        return {"seeded": False, "message": "Database already contains users; skipping seed."}

    users = [
        ("Maya Patel (Admin)", "admin@ecotrack.local", hash_password("Admin@123"), "admin"),
        ("Liam Chen (Collector)", "staff@ecotrack.local", hash_password("Staff@123"), "staff"),
        ("Elena Gomez (Collector)", "elena.staff@ecotrack.local", hash_password("Staff@123"), "staff"),
        ("Alex Rivera (Citizen)", "citizen@ecotrack.local", hash_password("Citizen@123"), "citizen"),
    ]
    user_ids = {}
    for full_name, email, pw_hash, role in users:
        uid = execute(
            "INSERT INTO users (full_name, email, password_hash, role, is_active) VALUES (%s, %s, %s, %s, 1)",
            (full_name, email, pw_hash, role),
        )
        user_ids[email] = uid

    admin_id = user_ids["admin@ecotrack.local"]
    staff1_id = user_ids["staff@ecotrack.local"]
    staff2_id = user_ids["elena.staff@ecotrack.local"]
    citizen_id = user_ids["citizen@ecotrack.local"]

    sample_reports = [
        {
            "user_id": citizen_id,
            "assigned_to": staff1_id,
            "location": "Oak Street Market",
            "description": "Overflowing plastic bottles and packaging near market entrance",
            "overflow_level": "critical",
            "overflow_percentage": 95,
            "waste_category": "Plastic",
            "status": "pending",
            "hours_ago": 48,
            "collected_hours_ago": None,
            "repeats": 2,
            "reviewed_by": admin_id,
            "review_notes": "Manually verified during seed setup",
        },
        {
            "user_id": citizen_id,
            "assigned_to": staff1_id,
            "location": "Oak Street Market",
            "description": "Second bin near north stall also at capacity with plastic bags",
            "overflow_level": "high",
            "overflow_percentage": 80,
            "waste_category": "Plastic",
            "status": "assigned",
            "hours_ago": 40,
            "collected_hours_ago": None,
            "repeats": 2,
            "reviewed_by": admin_id,
            "review_notes": "Manually verified during seed setup",
        },
        {
            "user_id": citizen_id,
            "assigned_to": staff2_id,
            "location": "Greenwood Park North",
            "description": "Compost bin overflowing after weekend picnic",
            "overflow_level": "high",
            "overflow_percentage": 75,
            "waste_category": "Organic",
            "status": "in_progress",
            "hours_ago": 60,
            "collected_hours_ago": None,
            "repeats": 0,
            "reviewed_by": admin_id,
            "review_notes": "Manually verified during seed setup",
        },
        {
            "user_id": citizen_id,
            "assigned_to": staff1_id,
            "location": "Central Station Plaza",
            "description": "Stacked cardboard boxes blocking pedestrian walkway",
            "overflow_level": "medium",
            "overflow_percentage": 55,
            "waste_category": "Cardboard",
            "status": "collected",
            "hours_ago": 72,
            "collected_hours_ago": 48,
            "repeats": 0,
            "reviewed_by": staff1_id,
            "review_notes": "Confirmed cardboard at pickup",
        },
        {
            "user_id": citizen_id,
            "assigned_to": staff2_id,
            "location": "Riverside Tech Hub",
            "description": "Recycling cage full of aluminum cans and scrap metal",
            "overflow_level": "high",
            "overflow_percentage": 72,
            "waste_category": "Metal",
            "status": "collected",
            "hours_ago": 96,
            "collected_hours_ago": 80,
            "repeats": 0,
            "reviewed_by": staff2_id,
            "review_notes": "Confirmed metal cans at pickup",
        },
        {
            "user_id": citizen_id,
            "assigned_to": None,
            "location": "Maple Avenue Block B",
            "description": "Broken glass bottles beside recycling dropoff",
            "overflow_level": "medium",
            "overflow_percentage": 60,
            "waste_category": "Glass",
            "status": "pending",
            "hours_ago": 12,
            "collected_hours_ago": None,
            "repeats": 0,
            "reviewed_by": None,
            "review_notes": "Awaiting manual verification or trained MobileNetV2 inference",
        },
        {
            "user_id": citizen_id,
            "assigned_to": None,
            "location": "Oak Street Market",
            "description": "Paper flyers and food cartons piling up behind kiosk",
            "overflow_level": "low",
            "overflow_percentage": 30,
            "waste_category": "Paper",
            "status": "pending",
            "hours_ago": 4,
            "collected_hours_ago": None,
            "repeats": 2,
            "reviewed_by": None,
            "review_notes": "Awaiting manual verification or trained MobileNetV2 inference",
        },
    ]

    report_ids = []
    for item in sample_reports:
        created_str = _ts(item["hours_ago"])
        collected_str = _ts(item["collected_hours_ago"]) if item["collected_hours_ago"] is not None else None
        ref_time = (
            datetime.now(timezone.utc) - timedelta(hours=item["collected_hours_ago"])
            if item["collected_hours_ago"] is not None
            else datetime.now(timezone.utc)
        )
        prio = calculate_priority(
            overflow_percentage=item["overflow_percentage"],
            created_at=created_str,
            repeat_count=item["repeats"],
            reference_time=ref_time,
        )
        rid = execute(
            """
            INSERT INTO waste_reports (
                user_id, assigned_to, location, normalized_location, description,
                overflow_level, overflow_percentage, waste_category, status,
                priority_score, priority_level, priority_explanation, created_at, updated_at, collected_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                item["user_id"],
                item["assigned_to"],
                item["location"],
                normalize_location(item["location"]),
                item["description"],
                item["overflow_level"],
                item["overflow_percentage"],
                item["waste_category"],
                item["status"],
                prio["priority_score"],
                prio["priority_level"],
                prio["priority_explanation"],
                created_str,
                collected_str or created_str,
                collected_str,
            ),
        )
        report_ids.append(rid)

        needs_review = 0 if item["reviewed_by"] else 1
        manual_cat = item["waste_category"] if item["reviewed_by"] else None
        reviewed_at = _ts(item["hours_ago"] - 1) if item["reviewed_by"] else None
        execute(
            """
            INSERT INTO waste_predictions (
                report_id, predicted_category, confidence_score, model_version,
                model_available, needs_manual_review, manual_category, reviewed_by, review_notes, reviewed_at, created_at
            ) VALUES (%s, NULL, 0.0, 'unavailable', 0, %s, %s, %s, %s, %s, %s)
            """,
            (
                rid,
                needs_review,
                manual_cat,
                item["reviewed_by"],
                item["review_notes"],
                reviewed_at,
                created_str,
            ),
        )

    logs = [
        (report_ids[1], staff1_id, "pending", "assigned", "Assigned to Route North-1 morning pickup", _ts(20)),
        (report_ids[2], staff2_id, "pending", "assigned", "Assigned to Parks compost crew", _ts(30)),
        (report_ids[2], staff2_id, "assigned", "in_progress", "Crew en route with organic compactor", _ts(6)),
        (report_ids[3], staff1_id, "pending", "in_progress", "Dispatched flatbed truck for cardboard bales", _ts(52)),
        (report_ids[3], staff1_id, "in_progress", "collected", "All cardboard cleared and transported to recycling center", _ts(48)),
        (report_ids[4], staff2_id, "pending", "collected", "Metal bin emptied and sanitized", _ts(80)),
    ]
    for rid, sid, prev_s, new_s, notes, created_str in logs:
        execute(
            """
            INSERT INTO collection_logs (report_id, staff_id, previous_status, new_status, notes, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (rid, sid, prev_s, new_s, notes, created_str),
        )

    return {"seeded": True, "users": len(users), "reports": len(report_ids), "logs": len(logs)}
