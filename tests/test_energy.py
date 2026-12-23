"""Verify daily attribution, repeated imports and corrected history."""
import importlib
import sys
import types
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

package = types.ModuleType("energy_test_package")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/szxcgas")]
sys.modules[package.__name__] = package
energy = importlib.import_module("energy_test_package.energy")


class EnergyTests(unittest.TestCase):
    def test_daily_date_and_initial_baseline(self):
        rows = energy.statistics_rows({'2026-12-20': 2.5, '2026-12-21': 1.25})
        self.assertEqual(rows[0]['start'], datetime(2026, 12, 19, 15, tzinfo=timezone.utc))
        self.assertEqual(rows[1]['start'], datetime(2026, 12, 19, 16, tzinfo=timezone.utc))
        self.assertEqual([row['sum'] for row in rows], [0.0, 2.5, 2.5, 3.75])

    def test_repeated_query_does_not_add_twice(self):
        incoming = {'2026-12-20': 2.5}
        first = energy.merge_records({}, incoming, date(2026, 12, 22))
        second = energy.merge_records(first, incoming, date(2026, 12, 22))
        self.assertEqual(energy.statistics_rows(first), energy.statistics_rows(second))

    def test_correction_updates_later_sums_and_retains_old_month(self):
        saved = {'2026-11-01': 1, '2026-12-20': 2, '2026-12-21': 3}
        merged = energy.merge_records(saved, {'2026-12-20': 4}, date(2026, 12, 22))
        self.assertEqual([r['sum'] for r in energy.statistics_rows(merged)], [0, 1, 1, 5, 5, 8])

    def test_today_and_future_not_imported_as_completed_days(self):
        merged = energy.merge_records({}, {'2026-12-21': 2, '2026-12-22': 5,
                                          '2026-12-23': 8}, date(2026, 12, 22))
        self.assertEqual(merged, {'2026-12-21': 2})

    def test_missing_days_not_fabricated(self):
        rows = energy.statistics_rows({'2026-12-19': 0.1, '2026-12-21': 0.2})
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]['sum'], 0.3)

    def test_older_history_overwrites_previous_initial_baseline(self):
        initial = energy.statistics_rows({'2026-12-21': 2})
        updated = energy.statistics_rows({'2026-12-19': 1, '2026-12-21': 2})
        database = {row['start']: row['sum'] for row in initial}
        database.update({row['start']: row['sum'] for row in updated})
        sums = [v for k, v in sorted(database.items())]
        self.assertEqual(sums, [0, 1, 1, 3])

    def test_cost_rows_use_tier1_price(self):
        rows = energy.cost_statistics_rows({'2026-12-20': 10, '2026-12-21': 5})
        self.assertEqual([row['sum'] for row in rows], [0.0, 30.2, 30.2, 45.3])

    def test_cost_day_crossing_tier_boundary_is_split(self):
        # 395 m³ already used this year, then a 10 m³ day:
        # 5 m³ at 3.02 + 5 m³ at 3.62.
        rows = energy.cost_statistics_rows(
            {'2026-06-01': 395, '2026-06-02': 10})
        self.assertAlmostEqual(rows[-1]['sum'], 395 * 3.02 + 5 * 3.02 + 5 * 3.62)

    def test_cost_tiers_reset_each_year_but_sum_keeps_growing(self):
        rows = energy.cost_statistics_rows(
            {'2026-12-31': 500, '2027-01-01': 10})
        # 2026: 400*3.02 + 100*3.62; 2027 day back at tier 1 price.
        self.assertAlmostEqual(rows[-1]['sum'], 400 * 3.02 + 100 * 3.62 + 10 * 3.02)

    def test_cost_rows_align_with_usage_rows(self):
        records = {'2026-12-20': 2.5, '2026-12-21': 1.25}
        usage = energy.statistics_rows(records)
        cost = energy.cost_statistics_rows(records)
        self.assertEqual([r['start'] for r in usage],
                         [r['start'] for r in cost])


if __name__ == '__main__':
    unittest.main()
