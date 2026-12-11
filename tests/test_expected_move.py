import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from private_replay import expected_move, ExpectedMoveView


def chart(rows):
    return {"chart": {"result": [{
        "timestamp": [int(datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("America/New_York")).timestamp()) for day, _ in rows],
        "indicators": {"quote": [{"close": [value for _, value in rows]}]},
    }]}}


class ExpectedMoveTests(unittest.TestCase):
    def test_prior_close_not_intraday_or_future(self):
        result = expected_move("DATE,CLOSE\n12/10/2026,16\n12/11/2026,99\n", chart([
            ("2026-12-10", 7000), ("2026-12-11", 9000)]), "2026-12-11")
        self.assertEqual((result["points"], result["upper"], result["lower"]), (70, 7070, 6930))

    def test_monday_uses_friday(self):
        result = expected_move("DATE,CLOSE\n12/11/2026,16\n", chart([("2026-12-11", 7000)]), "2026-12-14")
        self.assertEqual(result["prior_day"], "2026-12-11")

    def test_mismatched_dates_rejected(self):
        with self.assertRaises(ValueError):
            expected_move("DATE,CLOSE\n12/09/2026,16\n", chart([("2026-12-09", 7000), ("2026-12-10", 7050)]), "2026-12-11")

    def test_stale_or_nonfinite_rejected(self):
        for csv in ("DATE,CLOSE\n11/01/2026,16\n", "DATE,CLOSE\n12/10/2026,nan\n"):
            with self.assertRaises(ValueError):
                expected_move(csv, chart([("2026-12-10", 7000)]), "2026-12-11")

    def test_new_session_does_not_reuse_old_levels(self):
        view = ExpectedMoveView()
        view.day, view.result, view.pending = "2026-12-10", {"state": "ready"}, True
        self.assertEqual(view.read("2026-12-11"), {"state": "pending", "day": "2026-12-11"})


if __name__ == "__main__":
    unittest.main()
