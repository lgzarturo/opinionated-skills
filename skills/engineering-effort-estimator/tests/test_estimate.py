"""Deterministic unit tests for engineering-effort-estimator."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import estimate as eee  # noqa: E402


def make_estimate(
    *,
    dimensions: dict[str, int | None] | None = None,
    effort_points: int | None = 15,
    size: str | None = "M",
    risk: str = "medium",
    revision: int = 1,
    supersedes: str | None = None,
    commit: str = "0" * 40,
    evidence: list[dict[str, object]] | None = None,
    cohort: str = "team-workflow-v1",
) -> dict[str, object]:
    dims = (
        dimensions
        if dimensions is not None
        else {
            "technical_complexity": 3,
            "change_scope": 3,
            "validation_complexity": 4,
            "human_supervision": 3,
            "uncertainty": 2,
        }
    )
    ev = (
        evidence
        if evidence is not None
        else [
            {
                "id": "E01",
                "area": "implementation",
                "path": "src/app.py",
                "start_line": 1,
                "end_line": 2,
                "excerpt": "def handle():",
            }
        ]
    )
    return {
        "schema_version": "0.1.0",
        "synthetic": False,
        "estimate_id": f"est-chg-1-r{revision}",
        "change_id": "chg-1",
        "revision": revision,
        "supersedes": supersedes,
        "created_at": "2026-11-28T15:00:00Z",
        "cohort": cohort,
        "change_type": "feature",
        "title": "Sample change",
        "repository": {"commit": commit, "dirty": False},
        "dimensions": dims,
        "effort_points": effort_points,
        "size": size,
        "risk": risk,
        "confidence": "medium",
        "evidence": ev,
        "acceptance_criteria": [
            {"id": "AC01", "criterion": "Works", "verification": "Unit test"}
        ],
    }


def make_history_record(
    *,
    change_id: str,
    cohort: str = "team-workflow-v1",
    size: str = "M",
    cycle_time_days: float = 4.0,
    estimated_at: datetime,
    completed_at: datetime,
    status: str = "completed",
    scope_changed: bool = False,
    synthetic: bool = False,
) -> dict[str, object]:
    started_at = completed_at - timedelta(days=cycle_time_days)
    return {
        "schema_version": "0.1.0",
        "synthetic": synthetic,
        "change_id": change_id,
        "baseline_estimate_id": f"est-{change_id}-r1",
        "cohort": cohort,
        "estimated_at": estimated_at.isoformat().replace("+00:00", "Z"),
        "started_at": started_at.isoformat().replace("+00:00", "Z"),
        "completed_at": completed_at.isoformat().replace("+00:00", "Z"),
        "effort_points": {"XS": 6, "S": 9, "M": 14, "L": 18, "XL": 22}[size],
        "size": size,
        "risk": "medium",
        "status": status,
        "scope_changed": scope_changed,
        "cycle_time_days": cycle_time_days,
    }


class TestRubricAndValidation(unittest.TestCase):
    def test_eep_score_and_size_boundaries(self) -> None:
        cases = [
            ((1, 1, 1, 1, 1), 5, "XS"),
            ((2, 2, 1, 1, 1), 7, "XS"),
            ((2, 2, 2, 1, 1), 8, "S"),
            ((2, 2, 3, 2, 2), 11, "S"),
            ((3, 2, 3, 2, 2), 12, "M"),
            ((3, 3, 4, 3, 2), 15, "M"),
            ((3, 3, 4, 3, 3), 16, "L"),
            ((4, 4, 4, 4, 4), 20, "L"),
            ((4, 4, 5, 4, 4), 21, "XL"),
            ((5, 5, 5, 5, 5), 25, "XL"),
        ]
        for scores, expected_eep, expected_size in cases:
            dims = dict(zip(eee.DIMENSIONS, scores))
            total, size, errors = eee.compute_eep(dims)
            self.assertEqual(errors, [])
            self.assertEqual(total, expected_eep)
            self.assertEqual(size, expected_size)

    def test_unknown_dimension_yields_null_and_triggers_discovery(self) -> None:
        dims = {
            "technical_complexity": 3,
            "change_scope": None,
            "validation_complexity": 3,
            "human_supervision": 2,
            "uncertainty": 4,
        }
        est = make_estimate(dimensions=dims, effort_points=None, size=None)
        result = eee.validate_estimate(est)
        self.assertTrue(result["valid"])
        self.assertIsNone(result["computed"]["effort_points"])
        self.assertIsNone(result["computed"]["size"])
        self.assertTrue(result["computed"]["has_unknown_dimension"])
        self.assertTrue(result["computed"]["discovery_recommended"])

    def test_rejects_mismatched_totals_booleans_and_missing_supersedes(self) -> None:
        bad_est = make_estimate(effort_points=99, size="XS", revision=2, supersedes=None)
        result = eee.validate_estimate(bad_est)
        self.assertFalse(result["valid"])
        joined = " ".join(result["errors"])
        self.assertIn("effort_points", joined)
        self.assertIn("size", joined)
        self.assertIn("supersedes", joined)

        bool_dims = {d: True for d in eee.DIMENSIONS}
        _, _, dim_errors = eee.compute_eep(bool_dims)
        self.assertEqual(len(dim_errors), 5)

    def test_bundled_example_estimate_validates(self) -> None:
        example_path = SKILL_DIR / "assets" / "estimate.example.json"
        estimate = json.loads(example_path.read_text(encoding="utf-8"))
        result = eee.validate_estimate(estimate)
        self.assertTrue(result["valid"], msg=result["errors"])
        self.assertEqual(result["computed"]["effort_points"], 15)
        self.assertEqual(result["computed"]["size"], "M")
        self.assertTrue(result["computed"]["strengthened_verification_required"])


class TestGitEvidenceVerification(unittest.TestCase):
    def _init_temp_repo(self, root: Path) -> str:
        def git(*args: str) -> str:
            proc = subprocess.run(
                ["git", "-C", str(root), *args],
                capture_output=True,
                text=True,
                check=True,
            )
            return proc.stdout.strip()

        git("init")
        git("config", "user.email", "test@example.com")
        git("config", "user.name", "EEE Test")
        src = root / "src"
        src.mkdir(parents=True)
        (src / "security.py").write_text(
            "class AuthFilter:\n"
            "    def verify(self, token: str) -> bool:\n"
            "        return bool(token)\n",
            encoding="utf-8",
        )
        git("add", "src/security.py")
        git("commit", "-m", "initial commit")
        return git("rev-parse", "HEAD")

    def test_git_evidence_passes_and_detects_mismatches_and_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            commit = self._init_temp_repo(repo)

            good_est = make_estimate(
                commit=commit,
                evidence=[
                    {
                        "id": "E01",
                        "area": "security",
                        "path": "src/security.py",
                        "start_line": 1,
                        "end_line": 2,
                        "excerpt": "def verify(self, token: str) -> bool:",
                    }
                ],
            )
            ok_res = eee.validate_estimate(good_est, repo_path=repo)
            self.assertTrue(ok_res["valid"], msg=ok_res["errors"])
            self.assertEqual(ok_res["git_verification"]["verified_evidence_ids"], ["E01"])

            # Modify working tree without committing: committed evidence still matches, warning emitted.
            (repo / "src" / "security.py").write_text("# uncommitted edit\n", encoding="utf-8")
            dirty_res = eee.validate_estimate(good_est, repo_path=repo)
            self.assertTrue(dirty_res["valid"])
            self.assertTrue(dirty_res["git_verification"]["working_tree_dirty"])

            # Wrong excerpt must fail.
            wrong_est = make_estimate(
                commit=commit,
                evidence=[
                    {
                        "id": "E01",
                        "area": "security",
                        "path": "src/security.py",
                        "start_line": 1,
                        "end_line": 2,
                        "excerpt": "def nonexistent():",
                    }
                ],
            )
            bad_res = eee.validate_estimate(wrong_est, repo_path=repo)
            self.assertFalse(bad_res["valid"])
            self.assertTrue(any("excerpt not found" in err for err in bad_res["errors"]))

            # Path traversal and flag-like commit ref must be rejected.
            traversal_est = make_estimate(
                commit="--help",
                evidence=[
                    {
                        "id": "E01",
                        "area": "security",
                        "path": "../outside.py",
                        "start_line": 1,
                        "end_line": 1,
                        "excerpt": "secret",
                    }
                ],
            )
            trav_res = eee.validate_estimate(traversal_est, repo_path=repo)
            self.assertFalse(trav_res["valid"])
            joined = " ".join(trav_res["errors"])
            self.assertIn("..", joined)
            self.assertIn("invalid git commit", joined)


class TestForecastingAndCohortIsolation(unittest.TestCase):
    def test_empirical_quantile_and_forecast_dates(self) -> None:
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        self.assertAlmostEqual(eee.empirical_quantile(values, 0.50), 3.0)
        self.assertAlmostEqual(eee.empirical_quantile(values, 0.85), 4.4)

        base = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        # 20 comparable M records with P50 = 3.0 and P85 = 6.0 (or exact known distribution)
        durations = [2.0] * 5 + [3.0] * 10 + [6.0] * 5
        history = [
            make_history_record(
                change_id=f"chg-m-{i}",
                size="M",
                cycle_time_days=d,
                estimated_at=base + timedelta(days=i * 3),
                completed_at=base + timedelta(days=i * 3 + d),
            )
            for i, d in enumerate(durations)
        ]
        # Add noise records that MUST be excluded
        history.extend(
            [
                make_history_record(
                    change_id="chg-other-cohort",
                    cohort="other-team",
                    size="M",
                    cycle_time_days=99.0,
                    estimated_at=base,
                    completed_at=base + timedelta(days=99),
                ),
                make_history_record(
                    change_id="chg-synthetic",
                    size="M",
                    cycle_time_days=99.0,
                    estimated_at=base,
                    completed_at=base + timedelta(days=99),
                    synthetic=True,
                ),
                make_history_record(
                    change_id="chg-scope-changed",
                    size="M",
                    cycle_time_days=99.0,
                    estimated_at=base,
                    completed_at=base + timedelta(days=99),
                    scope_changed=True,
                ),
                make_history_record(
                    change_id="chg-cancelled",
                    size="M",
                    cycle_time_days=99.0,
                    estimated_at=base,
                    completed_at=base + timedelta(days=99),
                    status="cancelled",
                ),
            ]
        )

        est = make_estimate(size="M", effort_points=15)
        fc = eee.forecast_estimate(est, history, planned_start=date(2026, 12, 1), min_sample=20)
        self.assertEqual(fc["status"], "ok")
        self.assertEqual(fc["segment_sample_count"], 20)
        self.assertAlmostEqual(fc["p50_days"], 3.0)
        self.assertAlmostEqual(fc["p85_days"], 6.0)
        self.assertEqual(fc["p50_date"], "2026-12-04")
        self.assertEqual(fc["p85_date"], "2026-12-07")
        self.assertEqual(fc["excluded_counts"]["other_cohort"], 1)
        self.assertEqual(fc["excluded_counts"]["synthetic"], 1)
        self.assertEqual(fc["excluded_counts"]["scope_changed"], 1)
        self.assertEqual(fc["excluded_counts"]["non_completed"], 1)

    def test_insufficient_history_and_synthetic_assets_excluded(self) -> None:
        est = make_estimate(size="M", effort_points=15)
        bundled_history = eee.load_history(SKILL_DIR / "assets" / "history.example.jsonl")
        fc = eee.forecast_estimate(est, bundled_history, planned_start=date(2026, 12, 1), min_sample=1)
        self.assertEqual(fc["status"], "insufficient_history")
        self.assertEqual(fc["segment_sample_count"], 0)
        self.assertEqual(fc["excluded_counts"]["synthetic"], len(bundled_history))
        self.assertIsNone(fc["p50_date"])
        self.assertIsNone(fc["p85_date"])


class TestChronologicalBacktest(unittest.TestCase):
    def test_prevents_future_data_leakage(self) -> None:
        # Record 0 was estimated on Jan 1, completed on Jan 2 (duration 1d).
        # Record 1 was estimated on Jan 2, completed on Jan 20 (duration 18d) -> NOT finished by Jan 5!
        # Target Record 2 was estimated on Jan 5, completed on Jan 7 (duration 2d).
        # With min_segment_sample=1, Target 2 MUST ONLY see Record 0 (duration 1d), never Record 1 (18d).
        t0 = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        records = [
            make_history_record(
                change_id="c0",
                size="S",
                cycle_time_days=1.0,
                estimated_at=t0,
                completed_at=t0 + timedelta(days=1),
            ),
            make_history_record(
                change_id="c1-unfinished-at-t2",
                size="S",
                cycle_time_days=18.0,
                estimated_at=t0 + timedelta(days=1),
                completed_at=t0 + timedelta(days=19),
            ),
            make_history_record(
                change_id="c2-target",
                size="S",
                cycle_time_days=2.0,
                estimated_at=t0 + timedelta(days=4),
                completed_at=t0 + timedelta(days=6),
            ),
        ]
        # Only c2-target has >=1 completed prior record (c0); c1 has c0 (completed Jan 2 <= Jan 2).
        # Specifically verify c1's future completion (18.0) cannot leak into c2-target's forecast:
        # For c1 (actual=18, pred=1): abs_err = 17.
        # For c2 (actual=2, pred=1): abs_err = 1. (If c1 leaked, pred would be median(1,18)=9.5, abs_err=7.5!)
        res = eee.backtest_history(records, cohort="team-workflow-v1", min_segment_sample=1, min_paired_targets=2)
        self.assertEqual(res["paired_targets_count"], 2)
        # Median of [17.0, 1.0] is 9.0. If c1 leaked into c2, abs errors would be [17.0, 7.5] -> median 12.25.
        self.assertAlmostEqual(res["eep"]["median_abs_error"], 9.0)

    def test_eep_outperforms_unsegmented_baseline_when_sizes_separate_durations(self) -> None:
        # Build chronological history where XS takes ~1 day and L takes ~10 days.
        # Unsegmented baseline mixes 1d and 10d; EEP segments cleanly and must beat baseline.
        start = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        records: list[dict[str, object]] = []
        cursor = start
        for i in range(40):
            # Pair one XS and one L sequentially so prior pool grows cleanly without overlap
            xs_est = cursor
            xs_done = xs_est + timedelta(days=1)
            records.append(
                make_history_record(
                    change_id=f"xs-{i:02d}",
                    size="XS",
                    cycle_time_days=1.0 + (i % 3) * 0.2,
                    estimated_at=xs_est,
                    completed_at=xs_done,
                )
            )
            cursor = xs_done + timedelta(hours=1)

            l_est = cursor
            l_done = l_est + timedelta(days=10)
            records.append(
                make_history_record(
                    change_id=f"l-{i:02d}",
                    size="L",
                    cycle_time_days=10.0 + (i % 3) * 0.5,
                    estimated_at=l_est,
                    completed_at=l_done,
                )
            )
            cursor = l_done + timedelta(hours=1)

        res = eee.backtest_history(
            records,
            cohort="team-workflow-v1",
            min_segment_sample=20,
            min_paired_targets=30,
        )
        self.assertTrue(res["sufficient_sample"])
        self.assertEqual(res["paired_targets_count"], 40)
        self.assertEqual(res["verdict"], "eep_outperforms_baseline")
        self.assertLess(res["eep"]["median_abs_error"], res["baseline"]["median_abs_error"])
        self.assertLess(res["eep"]["pinball_loss_p85"], res["baseline"]["pinball_loss_p85"])
        self.assertLess(res["comparison"]["pinball_loss_p85_delta"], 0.0)


if __name__ == "__main__":
    unittest.main()
