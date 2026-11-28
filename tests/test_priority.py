"""Unit tests for the EcoTrack AI Smart Priority Engine."""

from datetime import datetime, timedelta, timezone
import unittest

from app.services.priority import (
    calculate_priority,
    normalize_location,
    resolve_overflow_percentage,
)


class PriorityEngineTests(unittest.TestCase):
    def test_exact_weighted_calculation(self):
        now = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
        created = now - timedelta(hours=36)  # 50% of 72h SLA -> 15.0 pts (30% wt)
        # Overflow 80% -> 40.0 pts (50% wt)
        # Repeats 3 (cap) -> 20.0 pts (20% wt)
        result = calculate_priority(
            overflow_percentage=80,
            created_at=created,
            repeat_count=3,
            reference_time=now,
        )
        self.assertEqual(result["priority_score"], 75.0)
        self.assertEqual(result["priority_level"], "high")
        self.assertEqual(result["breakdown"]["overflow_points"], 40.0)
        self.assertEqual(result["breakdown"]["waiting_points"], 15.0)
        self.assertEqual(result["breakdown"]["repeat_points"], 20.0)
        self.assertIn("50% wt", result["priority_explanation"])
        self.assertIn("30% wt", result["priority_explanation"])
        self.assertIn("20% wt", result["priority_explanation"])

    def test_low_and_medium_thresholds(self):
        now = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
        low_res = calculate_priority(20, now, repeat_count=0, reference_time=now)
        self.assertEqual(low_res["priority_score"], 10.0)
        self.assertEqual(low_res["priority_level"], "low")

        med_res = calculate_priority(80, now - timedelta(hours=12), repeat_count=0, reference_time=now)
        # 40 + (12/72 * 30 = 5.0) + 0 = 45.0
        self.assertEqual(med_res["priority_score"], 45.0)
        self.assertEqual(med_res["priority_level"], "medium")

    def test_waiting_and_repeat_caps(self):
        now = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
        res = calculate_priority(100, now - timedelta(hours=500), repeat_count=10, reference_time=now)
        self.assertEqual(res["priority_score"], 100.0)
        self.assertEqual(res["priority_level"], "high")

    def test_overflow_resolution_and_validation(self):
        self.assertEqual(resolve_overflow_percentage("critical", None), ("critical", 95))
        self.assertEqual(resolve_overflow_percentage(None, 72), ("high", 72))
        with self.assertRaises(ValueError):
            resolve_overflow_percentage(None, 120)
        with self.assertRaises(ValueError):
            resolve_overflow_percentage("extreme", None)

    def test_normalize_location(self):
        self.assertEqual(normalize_location("  Oak St., Market #1 "), "oak st market 1")


if __name__ == "__main__":
    unittest.main()
