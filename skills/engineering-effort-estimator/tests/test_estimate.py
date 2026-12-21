"""Deterministic unit tests for engineering-effort-estimator."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import os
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


class TestGitPrecedents(unittest.TestCase):
    def _git(self, repo: Path, *args: str, date_iso: str | None = None) -> str:
        env = os.environ.copy()
        if date_iso is not None:
            env["GIT_AUTHOR_DATE"] = date_iso
            env["GIT_COMMITTER_DATE"] = date_iso
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        return proc.stdout.strip()

    def _init_repo(self, repo: Path) -> str:
        self._git(repo, "init")
        self._git(repo, "checkout", "-b", "main")
        self._git(repo, "config", "user.email", "test@example.com")
        self._git(repo, "config", "user.name", "EEE Test")
        (repo / "src").mkdir(parents=True, exist_ok=True)
        (repo / "tests").mkdir(parents=True, exist_ok=True)
        (repo / "src" / "auth.py").write_text("def handle():\n    return True\n", encoding="utf-8")
        (repo / "tests" / "test_auth.py").write_text("def test_handle():\n    assert True\n", encoding="utf-8")
        self._git(repo, "add", ".")
        self._git(repo, "commit", "-m", "chore: initial scaffold", date_iso="2026-10-01T10:00:00Z")
        return self._git(repo, "rev-parse", "HEAD")

    def test_merge_based_repo_precedents_cochanges_and_hotspots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_repo(repo)

            # Merge 1: feat touching src/auth.py + tests/test_auth.py across 2 days.
            self._git(repo, "checkout", "-b", "feat-token")
            (repo / "src" / "auth.py").write_text(
                "def handle():\n    return 'token'\n", encoding="utf-8"
            )
            self._git(repo, "add", "src/auth.py")
            self._git(repo, "commit", "-m", "feat: check token", date_iso="2026-10-02T10:00:00Z")
            (repo / "tests" / "test_auth.py").write_text(
                "def test_handle():\n    assert 'token'\n", encoding="utf-8"
            )
            self._git(repo, "add", "tests/test_auth.py")
            self._git(repo, "commit", "-m", "test: cover token", date_iso="2026-10-04T10:00:00Z")
            self._git(repo, "checkout", "main")
            self._git(
                repo,
                "merge",
                "--no-ff",
                "feat-token",
                "-m",
                "Merge pull request #1: token check",
                date_iso="2026-10-04T12:00:00Z",
            )

            # Merge 2: fix touching src/auth.py + tests/test_auth.py across 1 day.
            self._git(repo, "checkout", "-b", "fix-empty")
            (repo / "src" / "auth.py").write_text(
                "def handle(v=''):\n    return bool(v)\n", encoding="utf-8"
            )
            self._git(repo, "add", "src/auth.py")
            self._git(repo, "commit", "-m", "fix: handle empty", date_iso="2026-10-10T09:00:00Z")
            (repo / "tests" / "test_auth.py").write_text(
                "def test_handle():\n    assert True\n    assert not False\n", encoding="utf-8"
            )
            self._git(repo, "add", "tests/test_auth.py")
            self._git(repo, "commit", "-m", "test: empty case", date_iso="2026-10-11T09:00:00Z")
            self._git(repo, "checkout", "main")
            self._git(
                repo,
                "merge",
                "--no-ff",
                "fix-empty",
                "-m",
                "Merge pull request #2: fix empty token",
                date_iso="2026-10-11T10:00:00Z",
            )

            res = eee.mine_git_precedents(
                repo_path=repo,
                target_paths=["src/auth.py"],
                commit="HEAD",
                since_days=90,
            )
            self.assertEqual(res["repository"]["workflow_style"], "merge_based")
            self.assertGreaterEqual(res["repository"]["merge_commit_ratio"], 0.30)
            self.assertEqual(len(res["precedents"]), 3)

            merge_units = [p for p in res["precedents"] if p["unit_type"] == "merge"]
            self.assertEqual(len(merge_units), 2)
            self.assertTrue(all(m["touches_tests"] for m in merge_units))
            self.assertTrue(any(abs((m["commit_span_days"] or 0.0) - 2.0) < 0.01 for m in merge_units))
            self.assertTrue(any(abs((m["commit_span_days"] or 0.0) - 1.0) < 0.01 for m in merge_units))

            cc_paths = [c["path"] for c in res["cochanged_files"]]
            self.assertIn("tests/test_auth.py", cc_paths)

            hotspot = res["hotspots"][0]
            self.assertEqual(hotspot["path"], "src/auth.py")
            self.assertEqual(hotspot["touch_count"], 3)
            self.assertEqual(hotspot["fix_commit_count"], 1)
            self.assertGreater(hotspot["total_churn_lines"], 0)

    def test_linear_repo_reports_null_commit_span_and_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_repo(repo)
            (repo / "src" / "auth.py").write_text("def handle():\n    return 2\n", encoding="utf-8")
            self._git(repo, "add", "src/auth.py")
            self._git(repo, "commit", "-m", "feat: linear update", date_iso="2026-10-05T10:00:00Z")

            res = eee.mine_git_precedents(repo_path=repo, target_paths=["src/auth.py"])
            self.assertEqual(res["repository"]["workflow_style"], "linear_or_squash")
            self.assertTrue(all(p["commit_span_days"] is None for p in res["precedents"]))
            self.assertTrue(any("linear or squash" in w for w in res["warnings"]))

    def test_target_path_security_rejections(self) -> None:
        bad_paths = [
            "../outside.py",
            "/etc/passwd",
            "C:\\Windows\\system32",
            "src\\auth.py",
            "-p",
            "--all",
            ".",
            "",
        ]
        for bad in bad_paths:
            norm, err = eee.validate_target_path(bad)
            self.assertIsNone(norm, msg=f"expected rejection for {bad!r}")
            self.assertIsNotNone(err, msg=f"expected error for {bad!r}")

    def test_validate_historical_precedents_and_anti_leakage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            base_commit = self._init_repo(repo)
            (repo / "src" / "auth.py").write_text("def handle():\n    return 2\n", encoding="utf-8")
            self._git(repo, "add", "src/auth.py")
            self._git(repo, "commit", "-m", "feat: pinned commit", date_iso="2026-10-05T10:00:00Z")
            pinned_commit = self._git(repo, "rev-parse", "HEAD")

            (repo / "src" / "auth.py").write_text("def handle():\n    return 3\n", encoding="utf-8")
            self._git(repo, "add", "src/auth.py")
            self._git(repo, "commit", "-m", "feat: future commit", date_iso="2026-10-10T10:00:00Z")
            future_commit = self._git(repo, "rev-parse", "HEAD")

            def make_est(precedent_commit: str) -> dict[str, object]:
                est = make_estimate(
                    commit=pinned_commit,
                    evidence=[
                        {
                            "id": "E01",
                            "area": "implementation",
                            "path": "src/auth.py",
                            "start_line": 1,
                            "end_line": 2,
                            "excerpt": "def handle():",
                        }
                    ],
                )
                est["historical_precedents"] = [
                    {
                        "id": "P01",
                        "commit": precedent_commit,
                        "unit_type": "commit",
                        "summary": "Initial scaffold",
                        "matched_paths": ["src/auth.py"],
                        "total_files_changed": 2,
                        "commit_span_days": None,
                        "relevance": "Same module.",
                    }
                ]
                est["dimension_rationale"] = {
                    "technical_complexity": {
                        "rationale": "Comparable change.",
                        "evidence_ids": ["E01"],
                        "precedent_ids": ["P01"],
                    }
                }
                return est

            ok_res = eee.validate_estimate(make_est(base_commit), repo_path=repo)
            self.assertTrue(ok_res["valid"], msg=ok_res["errors"])
            self.assertEqual(ok_res["git_verification"]["verified_precedent_ids"], ["P01"])

            missing_res = eee.validate_estimate(make_est("f" * 40), repo_path=repo)
            self.assertFalse(missing_res["valid"])
            self.assertTrue(any("not found" in e for e in missing_res["errors"]))

            future_res = eee.validate_estimate(make_est(future_commit), repo_path=repo)
            self.assertFalse(future_res["valid"])
            self.assertTrue(any("not an ancestor" in e for e in future_res["errors"]))

    def test_validate_precedent_ids_citation_check(self) -> None:
        est = make_estimate()
        est["dimension_rationale"] = {
            "change_scope": {
                "rationale": "Cites missing precedent.",
                "evidence_ids": ["E01"],
                "precedent_ids": ["P99"],
            }
        }
        res = eee.validate_estimate(est)
        self.assertFalse(res["valid"])
        self.assertTrue(any("unknown precedent id 'P99'" in e for e in res["errors"]))


if __name__ == "__main__":
    unittest.main()
