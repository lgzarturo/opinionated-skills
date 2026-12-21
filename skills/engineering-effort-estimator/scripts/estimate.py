#!/usr/bin/env python3
"""Deterministic validator, forecaster, and chronological backtester for EEE.

Zero external dependencies; requires Python 3.10+ (and Git for --repo checks).
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from typing import Any

DIMENSIONS = (
    "technical_complexity",
    "change_scope",
    "validation_complexity",
    "human_supervision",
    "uncertainty",
)

VALID_CHANGE_TYPES = {"feature", "defect", "maintenance", "security", "discovery"}
VALID_RISKS = {"low", "medium", "high", "critical"}
VALID_CONFIDENCES = {"low", "medium", "high"}
VALID_SIZES = ("XS", "S", "M", "L", "XL")
VALID_EVIDENCE_AREAS = {
    "architecture",
    "implementation",
    "contracts",
    "persistence",
    "dependencies",
    "security",
    "verification",
    "operations",
    "uncertainty",
}
VALID_PRECEDENT_UNIT_TYPES = {"merge", "commit"}

DEFAULT_MIN_SEGMENT_SAMPLE = 20
DEFAULT_MIN_PAIRED_TARGETS = 30
DEFAULT_MAX_COMMITS = 300
MAX_ALLOWED_COMMITS = 2000
DEFAULT_SINCE_DAYS = 365
DEFAULT_TOP_PRECEDENTS = 5
DEFAULT_TOP_COCHANGES = 10
DEFAULT_MIN_COCHANGE_RATIO = 0.25
BULK_CHANGE_FILE_THRESHOLD = 100

COMMIT_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@^~-]{0,127}$")
DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
FIX_SUBJECT_RE = re.compile(r"\b(fix|bug|hotfix|revert)\b", re.IGNORECASE)
TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs)(/|$)|(_test\.|\.test\.|\.spec\.)",
    re.IGNORECASE,
)


def parse_iso_datetime(value: Any, field_name: str = "timestamp") -> datetime:
    """Parse an ISO-8601 timestamp string (compatible with Python 3.10+)."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not a valid ISO-8601 timestamp: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_iso_date(value: str) -> date:
    """Parse YYYY-MM-DD date string."""
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid YYYY-MM-DD date: {value!r}") from exc


def is_strict_int(value: Any) -> bool:
    """Return True if value is an int and not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_finite_number(value: Any) -> bool:
    """Return True if value is an int/float (not bool) and finite."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def map_eep_to_size(effort_points: int) -> str:
    """Map an EEP sum (5..25) to its size bucket."""
    if 5 <= effort_points <= 7:
        return "XS"
    if 8 <= effort_points <= 11:
        return "S"
    if 12 <= effort_points <= 15:
        return "M"
    if 16 <= effort_points <= 20:
        return "L"
    if 21 <= effort_points <= 25:
        return "XL"
    raise ValueError(f"effort_points out of valid range 5..25: {effort_points}")


def compute_eep(dimensions: dict[str, Any]) -> tuple[int | None, str | None, list[str]]:
    """Compute (effort_points, size, errors) from the five EEP dimensions."""
    errors: list[str] = []
    if not isinstance(dimensions, dict):
        return None, None, ["dimensions must be an object"]

    extra_keys = sorted(set(dimensions.keys()) - set(DIMENSIONS))
    if extra_keys:
        errors.append(f"unexpected dimension keys: {', '.join(extra_keys)}")

    values: list[int | None] = []
    for dim in DIMENSIONS:
        if dim not in dimensions:
            errors.append(f"missing dimension: {dim}")
            continue
        val = dimensions[dim]
        if val is None:
            values.append(None)
        elif is_strict_int(val) and 1 <= val <= 5:
            values.append(val)
        else:
            errors.append(f"dimension '{dim}' must be an integer 1..5 or null, got {val!r}")

    if errors:
        return None, None, errors

    if any(v is None for v in values):
        return None, None, []

    total = sum(v for v in values if v is not None)
    return total, map_eep_to_size(total), []


def validate_repo_relative_path(raw_path: Any) -> tuple[str | None, str | None]:
    """Validate that an evidence path is safe and strictly repo-relative POSIX."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "evidence path must be a non-empty string"
    if "\x00" in raw_path:
        return None, "evidence path contains null byte"
    if "\\" in raw_path:
        return None, f"evidence path must use forward slashes: {raw_path!r}"
    if raw_path.startswith("/") or DRIVE_PREFIX_RE.match(raw_path):
        return None, f"evidence path must be repo-relative, not absolute: {raw_path!r}"
    posix = PurePosixPath(raw_path)
    if any(part in ("..", "") for part in posix.parts):
        return None, f"evidence path must not contain '..' or empty segments: {raw_path!r}"
    normalized = posix.as_posix()
    if normalized in (".", ""):
        return None, f"evidence path must point to a file: {raw_path!r}"
    return normalized, None


def validate_target_path(raw_path: Any) -> tuple[str | None, str | None]:
    """Validate a target file or directory path as safe repo-relative POSIX."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "target path must be a non-empty string"
    if "\x00" in raw_path:
        return None, "target path contains null byte"
    if "\\" in raw_path:
        return None, f"target path must use forward slashes: {raw_path!r}"
    if raw_path.startswith("-"):
        return None, f"target path must not start with '-': {raw_path!r}"
    if raw_path.startswith("/") or DRIVE_PREFIX_RE.match(raw_path):
        return None, f"target path must be repo-relative, not absolute: {raw_path!r}"
    stripped = raw_path.rstrip("/")
    if not stripped:
        return None, f"target path must not be empty: {raw_path!r}"
    posix = PurePosixPath(stripped)
    if any(part in ("..", "") for part in posix.parts):
        return None, f"target path must not contain parent-directory traversal or empty segments: {raw_path!r}"
    normalized = posix.as_posix()
    if normalized in (".", ""):
        return None, f"target path must point to a file or subdirectory: {raw_path!r}"
    return normalized, None


def _path_matches_target(file_path: str, target: str) -> bool:
    """Return True if file_path equals target or lives beneath directory target."""
    return file_path == target or file_path.startswith(target + "/")


def _parse_numstat(output: str) -> tuple[dict[str, int], int, int]:
    """Parse git --numstat output into (per_file_churn, total_additions, total_deletions)."""
    file_churn: dict[str, int] = {}
    total_additions = 0
    total_deletions = 0
    for raw_line in output.splitlines():
        if not raw_line.strip():
            continue
        parts = raw_line.split("\t", 2)
        if len(parts) != 3:
            continue
        add_raw, del_raw, raw_file = parts
        add_count = int(add_raw) if add_raw.isdigit() else 0
        del_count = int(del_raw) if del_raw.isdigit() else 0
        norm_file = raw_file.strip()
        if not norm_file:
            continue
        file_churn[norm_file] = file_churn.get(norm_file, 0) + add_count + del_count
        total_additions += add_count
        total_deletions += del_count
    return file_churn, total_additions, total_deletions


def _run_git(repo_path: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run git safely with explicit argument vector and no shell interpolation."""
    return subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def mine_git_precedents(
    repo_path: Path,
    target_paths: list[str],
    commit: str = "HEAD",
    max_commits: int = DEFAULT_MAX_COMMITS,
    since_days: int = DEFAULT_SINCE_DAYS,
    top_precedents: int = DEFAULT_TOP_PRECEDENTS,
    top_cochanges: int = DEFAULT_TOP_COCHANGES,
    min_cochange_ratio: float = DEFAULT_MIN_COCHANGE_RATIO,
) -> dict[str, Any]:
    """Mine historical Git precedents, co-changed files, and hotspots for target paths."""
    if not repo_path.exists() or not repo_path.is_dir():
        raise ValueError(f"repository path does not exist or is not a directory: {repo_path}")
    if not isinstance(commit, str) or not COMMIT_REF_RE.match(commit):
        raise ValueError(f"invalid git commit reference: {commit!r}")
    if not isinstance(target_paths, list) or not target_paths:
        raise ValueError("target_paths must be a non-empty list")

    normalized_targets: list[str] = []
    seen_targets: set[str] = set()
    for raw in target_paths:
        norm, err = validate_target_path(raw)
        if err or norm is None:
            raise ValueError(err or f"invalid target path: {raw!r}")
        if norm not in seen_targets:
            seen_targets.add(norm)
            normalized_targets.append(norm)

    if not is_strict_int(max_commits) or not (1 <= max_commits <= MAX_ALLOWED_COMMITS):
        raise ValueError(f"max_commits must be an integer between 1 and {MAX_ALLOWED_COMMITS}")
    if not is_strict_int(since_days) or since_days < 1:
        raise ValueError("since_days must be an integer >= 1")
    if not is_strict_int(top_precedents) or top_precedents < 1:
        raise ValueError("top_precedents must be an integer >= 1")
    if not is_strict_int(top_cochanges) or top_cochanges < 0:
        raise ValueError("top_cochanges must be an integer >= 0")
    if not is_finite_number(min_cochange_ratio) or not (0.0 <= float(min_cochange_ratio) <= 1.0):
        raise ValueError("min_cochange_ratio must be a finite number in [0.0, 1.0]")

    rev = _run_git(repo_path, ["rev-parse", "--verify", f"{commit}^{{commit}}"])
    if rev.returncode != 0:
        raise ValueError(f"commit not found in repository: {commit!r}")
    resolved_commit = rev.stdout.strip()

    head_time_proc = _run_git(repo_path, ["show", "-s", "--format=%cI", resolved_commit])
    if head_time_proc.returncode != 0 or not head_time_proc.stdout.strip():
        raise ValueError(f"unable to read commit timestamp for {resolved_commit}")
    head_dt = parse_iso_datetime(head_time_proc.stdout.strip(), "commit_timestamp")
    cutoff_dt = head_dt - timedelta(days=since_days)
    cutoff_iso = cutoff_dt.isoformat()

    warnings: list[str] = []
    # Topology detection on first-parent history inside window.
    topo_proc = _run_git(
        repo_path,
        [
            "log",
            "--first-parent",
            f"-n{max_commits}",
            f"--since={cutoff_iso}",
            "--format=%H%x1f%P%x1f%aI%x1f%cI%x1f%s",
            resolved_commit,
        ],
    )
    if topo_proc.returncode != 0:
        raise ValueError(f"git log failed: {topo_proc.stderr.strip()}")

    topo_lines = [ln for ln in topo_proc.stdout.splitlines() if ln.strip()]
    merge_count = 0
    for ln in topo_lines:
        parts = ln.split("\x1f", 4)
        if len(parts) >= 2 and len(parts[1].split()) >= 2:
            merge_count += 1
    total_topo = len(topo_lines)
    merge_commit_ratio = round(merge_count / total_topo, 4) if total_topo > 0 else 0.0
    if merge_commit_ratio >= 0.30:
        workflow_style = "merge_based"
    elif merge_commit_ratio >= 0.10:
        workflow_style = "mixed"
    else:
        workflow_style = "linear_or_squash"
        warnings.append(
            "Repository workflow appears linear or squash-merged; Git commit_span_days is omitted because branch durations are not preserved."
        )

    # Candidate change units touching any target path.
    cand_proc = _run_git(
        repo_path,
        [
            "log",
            "--first-parent",
            f"-n{max_commits}",
            f"--since={cutoff_iso}",
            "--format=%H%x1f%P%x1f%aI%x1f%cI%x1f%s",
            resolved_commit,
            "--",
            *normalized_targets,
        ],
    )
    if cand_proc.returncode != 0:
        raise ValueError(f"git log for target paths failed: {cand_proc.stderr.strip()}")

    units: list[dict[str, Any]] = []
    for raw_line in cand_proc.stdout.splitlines():
        if not raw_line.strip():
            continue
        fields = raw_line.split("\x1f", 4)
        if len(fields) != 5:
            continue
        sha, parents_str, _author_iso, commit_iso, subject = fields
        commit_dt = parse_iso_datetime(commit_iso, "committed_at")
        parents = parents_str.split()

        if len(parents) >= 2:
            unit_type = "merge"
            diff_proc = _run_git(
                repo_path,
                ["-c", "core.quotepath=false", "diff", "--numstat", "--no-renames", parents[0], sha],
            )
            branch_proc = _run_git(
                repo_path,
                ["log", "--format=%aI", f"{parents[0]}..{parents[1]}"],
            )
            branch_dts: list[datetime] = []
            if branch_proc.returncode == 0:
                for ts_line in branch_proc.stdout.splitlines():
                    ts_str = ts_line.strip()
                    if not ts_str:
                        continue
                    try:
                        branch_dts.append(parse_iso_datetime(ts_str, "branch_author_at"))
                    except ValueError:
                        continue
            commit_count = len(branch_dts)
            if commit_count >= 2:
                span_secs = max(0.0, (max(branch_dts) - min(branch_dts)).total_seconds())
                commit_span_days: float | None = round(span_secs / 86400.0, 4)
            else:
                commit_span_days = None
        else:
            unit_type = "commit"
            diff_proc = _run_git(
                repo_path,
                ["-c", "core.quotepath=false", "show", "--numstat", "--no-renames", "--format=", sha],
            )
            commit_count = 1
            commit_span_days = None

        if diff_proc.returncode != 0:
            continue

        file_churn, additions, deletions = _parse_numstat(diff_proc.stdout)
        files = sorted(file_churn.keys())
        if not files:
            continue

        matched_files = [
            f for f in files if any(_path_matches_target(f, tgt) for tgt in normalized_targets)
        ]
        if not matched_files:
            continue

        matched_targets = [
            tgt for tgt in normalized_targets if any(_path_matches_target(f, tgt) for f in files)
        ]
        total_files_changed = len(files)
        bulk_change = total_files_changed > BULK_CHANGE_FILE_THRESHOLD
        precision = len(matched_files) / total_files_changed
        recall = len(matched_targets) / len(normalized_targets)
        similarity_score = (
            round((2.0 * precision * recall) / (precision + recall), 4)
            if (precision + recall) > 0.0
            else 0.0
        )
        touches_tests = any(TEST_PATH_RE.search(f) for f in files)

        units.append(
            {
                "commit": sha,
                "committed_at": commit_dt.isoformat().replace("+00:00", "Z"),
                "_commit_ts": commit_dt.timestamp(),
                "subject": subject,
                "unit_type": unit_type,
                "similarity_score": similarity_score,
                "matched_files": matched_files,
                "total_files_changed": total_files_changed,
                "additions": additions,
                "deletions": deletions,
                "touches_tests": touches_tests,
                "commit_count": commit_count,
                "commit_span_days": commit_span_days,
                "bulk_change": bulk_change,
                "_file_churn": file_churn,
            }
        )

    ranked_units = sorted(
        units,
        key=lambda u: (u["bulk_change"], -u["similarity_score"], -u["_commit_ts"], u["commit"]),
    )
    precedents: list[dict[str, Any]] = []
    for u in ranked_units[:top_precedents]:
        precedents.append(
            {
                "commit": u["commit"],
                "committed_at": u["committed_at"],
                "subject": u["subject"],
                "unit_type": u["unit_type"],
                "similarity_score": u["similarity_score"],
                "matched_files": u["matched_files"],
                "total_files_changed": u["total_files_changed"],
                "additions": u["additions"],
                "deletions": u["deletions"],
                "touches_tests": u["touches_tests"],
                "commit_count": u["commit_count"],
                "commit_span_days": u["commit_span_days"],
                "bulk_change": u["bulk_change"],
            }
        )

    non_bulk_units = [u for u in units if not u["bulk_change"]]
    if len(non_bulk_units) < len(units):
        warnings.append(
            f"Excluded {len(units) - len(non_bulk_units)} bulk change unit(s) (>{BULK_CHANGE_FILE_THRESHOLD} files) from co-change and hotspot analysis."
        )

    cochanged_files: list[dict[str, Any]] = []
    if len(non_bulk_units) >= 2 and top_cochanges > 0:
        cochange_counts: dict[str, int] = {}
        denom = len(non_bulk_units)
        for u in non_bulk_units:
            for f in u["_file_churn"].keys():
                if any(_path_matches_target(f, tgt) for tgt in normalized_targets):
                    continue
                cochange_counts[f] = cochange_counts.get(f, 0) + 1
        candidates_cc: list[dict[str, Any]] = []
        for path, count in cochange_counts.items():
            ratio = round(count / denom, 4)
            if count >= 2 and ratio >= float(min_cochange_ratio):
                candidates_cc.append(
                    {
                        "path": path,
                        "cochange_count": count,
                        "cochange_ratio": ratio,
                    }
                )
        candidates_cc.sort(key=lambda c: (-c["cochange_ratio"], -c["cochange_count"], c["path"]))
        cochanged_files = candidates_cc[:top_cochanges]

    hotspot_map: dict[str, dict[str, Any]] = {}
    for u in non_bulk_units:
        is_fix = bool(FIX_SUBJECT_RE.search(u["subject"]))
        churn_map = u["_file_churn"]
        for f in u["matched_files"]:
            entry = hotspot_map.setdefault(
                f,
                {
                    "path": f,
                    "touch_count": 0,
                    "fix_commit_count": 0,
                    "total_churn_lines": 0,
                },
            )
            entry["touch_count"] += 1
            if is_fix:
                entry["fix_commit_count"] += 1
            entry["total_churn_lines"] += churn_map.get(f, 0)
    hotspots = sorted(
        hotspot_map.values(),
        key=lambda h: (-h["touch_count"], -h["fix_commit_count"], -h["total_churn_lines"], h["path"]),
    )

    return {
        "repository": {
            "resolved_commit": resolved_commit,
            "workflow_style": workflow_style,
            "merge_commit_ratio": merge_commit_ratio,
            "analyzed_units_count": len(units),
            "window": {
                "max_commits": max_commits,
                "since_days": since_days,
            },
        },
        "target_paths": normalized_targets,
        "precedents": precedents,
        "cochanged_files": cochanged_files,
        "hotspots": hotspots,
        "warnings": warnings,
        "caveats": [
            "commit_span_days is an indicative Git proxy, not empirical cycle_time_days.",
            "Do not import Git precedent timings into history.jsonl or forecasting quantiles.",
        ],
    }


def verify_git_evidence(
    repo_path: Path,
    commit: str,
    evidence_items: list[dict[str, Any]],
    precedent_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify pinned commit, literal file/line excerpts, and precedent ancestry against Git."""
    errors: list[str] = []
    warnings: list[str] = []
    checked_ids: list[str] = []
    verified_precedent_ids: list[str] = []

    if not repo_path.exists() or not repo_path.is_dir():
        return {
            "checked": False,
            "commit": commit,
            "resolved_commit": None,
            "working_tree_dirty": None,
            "verified_evidence_ids": [],
            "verified_precedent_ids": [],
            "errors": [f"repository path does not exist or is not a directory: {repo_path}"],
            "warnings": [],
        }

    if not isinstance(commit, str) or not COMMIT_REF_RE.match(commit):
        return {
            "checked": False,
            "commit": commit,
            "resolved_commit": None,
            "working_tree_dirty": None,
            "verified_evidence_ids": [],
            "verified_precedent_ids": [],
            "errors": [f"invalid git commit reference: {commit!r}"],
            "warnings": [],
        }

    rev = _run_git(repo_path, ["rev-parse", "--verify", f"{commit}^{{commit}}"])
    if rev.returncode != 0:
        return {
            "checked": False,
            "commit": commit,
            "resolved_commit": None,
            "working_tree_dirty": None,
            "verified_evidence_ids": [],
            "verified_precedent_ids": [],
            "errors": [f"commit not found in repository: {commit!r}"],
            "warnings": [],
        }
    resolved_commit = rev.stdout.strip()

    status_proc = _run_git(repo_path, ["status", "--porcelain"])
    working_tree_dirty = bool(status_proc.stdout.strip()) if status_proc.returncode == 0 else None
    if working_tree_dirty:
        warnings.append(
            "repository working tree has uncommitted changes; evidence was verified against committed snapshot only"
        )

    file_cache: dict[str, list[str] | None] = {}
    for item in evidence_items:
        ev_id = str(item.get("id", "<unknown>"))
        rel_path, path_err = validate_repo_relative_path(item.get("path"))
        if path_err or rel_path is None:
            errors.append(f"evidence {ev_id}: {path_err}")
            continue

        if rel_path not in file_cache:
            show_proc = _run_git(repo_path, ["show", f"{resolved_commit}:{rel_path}"])
            if show_proc.returncode != 0:
                file_cache[rel_path] = None
            else:
                normalized_text = show_proc.stdout.replace("\r\n", "\n").replace("\r", "\n")
                file_cache[rel_path] = normalized_text.split("\n")

        lines = file_cache[rel_path]
        if lines is None:
            errors.append(f"evidence {ev_id}: file '{rel_path}' not found at commit {resolved_commit[:12]}")
            continue

        start_line = item.get("start_line")
        end_line = item.get("end_line")
        excerpt = item.get("excerpt")
        if not is_strict_int(start_line) or not is_strict_int(end_line) or start_line < 1 or end_line < start_line:
            errors.append(f"evidence {ev_id}: invalid line range {start_line}..{end_line}")
            continue
        if end_line > len(lines):
            errors.append(
                f"evidence {ev_id}: end_line {end_line} exceeds file length {len(lines)} for '{rel_path}'"
            )
            continue

        snippet = "\n".join(lines[start_line - 1 : end_line])
        expected_excerpt = str(excerpt).replace("\r\n", "\n").replace("\r", "\n")
        if expected_excerpt not in snippet:
            errors.append(
                f"evidence {ev_id}: excerpt not found in '{rel_path}' lines {start_line}-{end_line}"
            )
            continue

        checked_ids.append(ev_id)

    for p_item in precedent_items or []:
        p_id = str(p_item.get("id", "<unknown>"))
        p_commit = p_item.get("commit")
        if not isinstance(p_commit, str) or not COMMIT_REF_RE.match(p_commit):
            errors.append(f"historical_precedent {p_id}: invalid git commit reference: {p_commit!r}")
            continue
        p_rev = _run_git(repo_path, ["rev-parse", "--verify", f"{p_commit}^{{commit}}"])
        if p_rev.returncode != 0:
            errors.append(f"historical_precedent {p_id}: commit not found in repository: {p_commit!r}")
            continue
        p_resolved = p_rev.stdout.strip()
        anc = _run_git(repo_path, ["merge-base", "--is-ancestor", p_resolved, resolved_commit])
        if anc.returncode != 0:
            errors.append(
                f"historical_precedent {p_id}: commit {p_resolved[:12]} is not an ancestor of pinned commit {resolved_commit[:12]}"
            )
            continue
        verified_precedent_ids.append(p_id)

    return {
        "checked": True,
        "commit": commit,
        "resolved_commit": resolved_commit,
        "working_tree_dirty": working_tree_dirty,
        "verified_evidence_ids": checked_ids,
        "verified_precedent_ids": verified_precedent_ids,
        "errors": errors,
        "warnings": warnings,
    }


def validate_estimate(estimate: dict[str, Any], repo_path: Path | None = None) -> dict[str, Any]:
    """Validate estimate record schema, rubric math, citations, and optional Git evidence."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(estimate, dict):
        return {
            "valid": False,
            "errors": ["estimate root must be a JSON object"],
            "warnings": [],
            "computed": None,
            "git_verification": None,
        }

    for key in ("estimate_id", "change_id", "cohort"):
        val = estimate.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"'{key}' must be a non-empty string")

    revision = estimate.get("revision")
    supersedes = estimate.get("supersedes")
    if not is_strict_int(revision) or revision < 1:
        errors.append("'revision' must be an integer >= 1")
    else:
        if revision == 1 and supersedes is not None:
            errors.append("'supersedes' must be null when revision is 1")
        if revision > 1:
            if not isinstance(supersedes, str) or not supersedes.strip():
                errors.append("'supersedes' must reference the previous estimate_id when revision > 1")
            if not isinstance(estimate.get("revision_notes"), str) or not estimate.get("revision_notes", "").strip():
                warnings.append("revision > 1 should include non-empty 'revision_notes' explaining scope/evidence deltas")

    try:
        parse_iso_datetime(estimate.get("created_at"), "created_at")
    except ValueError as exc:
        errors.append(str(exc))

    change_type = estimate.get("change_type")
    if change_type not in VALID_CHANGE_TYPES:
        errors.append(f"'change_type' must be one of {sorted(VALID_CHANGE_TYPES)}, got {change_type!r}")

    risk = estimate.get("risk")
    if risk not in VALID_RISKS:
        errors.append(f"'risk' must be one of {sorted(VALID_RISKS)}, got {risk!r}")

    confidence = estimate.get("confidence")
    if confidence not in VALID_CONFIDENCES:
        errors.append(f"'confidence' must be one of {sorted(VALID_CONFIDENCES)}, got {confidence!r}")

    dimensions = estimate.get("dimensions")
    computed_eep, computed_size, dim_errors = compute_eep(dimensions)
    errors.extend(dim_errors)

    if not dim_errors:
        if "effort_points" in estimate and estimate["effort_points"] != computed_eep:
            errors.append(
                f"'effort_points' ({estimate['effort_points']!r}) does not match computed sum ({computed_eep!r})"
            )
        if "size" in estimate and estimate["size"] != computed_size:
            errors.append(
                f"'size' ({estimate['size']!r}) does not match computed size ({computed_size!r})"
            )

    evidence = estimate.get("evidence")
    evidence_ids: set[str] = set()
    valid_evidence_items: list[dict[str, Any]] = []
    if not isinstance(evidence, list):
        errors.append("'evidence' must be a list")
    else:
        if not evidence:
            warnings.append("estimate has no repository evidence items; mark conclusions provisional")
        for idx, item in enumerate(evidence):
            if not isinstance(item, dict):
                errors.append(f"evidence[{idx}] must be an object")
                continue
            ev_id = item.get("id")
            if not isinstance(ev_id, str) or not ev_id.strip():
                errors.append(f"evidence[{idx}].id must be a non-empty string")
            elif ev_id in evidence_ids:
                errors.append(f"duplicate evidence id: {ev_id!r}")
            else:
                evidence_ids.add(ev_id)

            area = item.get("area")
            if area is not None and area not in VALID_EVIDENCE_AREAS:
                warnings.append(f"evidence[{idx}].area {area!r} is outside standard areas")

            _, path_err = validate_repo_relative_path(item.get("path"))
            if path_err:
                errors.append(f"evidence[{idx}]: {path_err}")

            start_line = item.get("start_line")
            end_line = item.get("end_line")
            if not is_strict_int(start_line) or start_line < 1:
                errors.append(f"evidence[{idx}].start_line must be an integer >= 1")
            if not is_strict_int(end_line) or (is_strict_int(start_line) and end_line < start_line):
                errors.append(f"evidence[{idx}].end_line must be an integer >= start_line")

            excerpt = item.get("excerpt")
            if not isinstance(excerpt, str) or not excerpt.strip():
                errors.append(f"evidence[{idx}].excerpt must be a non-empty string")

            valid_evidence_items.append(item)

    precedents = estimate.get("historical_precedents")
    precedent_ids: set[str] = set()
    valid_precedent_items: list[dict[str, Any]] = []
    if precedents is not None:
        if not isinstance(precedents, list):
            errors.append("'historical_precedents' must be a list when provided")
        else:
            for idx, item in enumerate(precedents):
                if not isinstance(item, dict):
                    errors.append(f"historical_precedents[{idx}] must be an object")
                    continue
                p_id = item.get("id")
                if not isinstance(p_id, str) or not p_id.strip():
                    errors.append(f"historical_precedents[{idx}].id must be a non-empty string")
                elif p_id in precedent_ids:
                    errors.append(f"duplicate historical_precedent id: {p_id!r}")
                else:
                    precedent_ids.add(p_id)

                p_commit = item.get("commit")
                if not isinstance(p_commit, str) or not COMMIT_REF_RE.match(p_commit):
                    errors.append(
                        f"historical_precedents[{idx}].commit must be a valid git commit reference, got {p_commit!r}"
                    )

                unit_type = item.get("unit_type")
                if unit_type not in VALID_PRECEDENT_UNIT_TYPES:
                    errors.append(
                        f"historical_precedents[{idx}].unit_type must be one of {sorted(VALID_PRECEDENT_UNIT_TYPES)}, got {unit_type!r}"
                    )

                for str_field in ("summary", "relevance"):
                    val = item.get(str_field)
                    if not isinstance(val, str) or not val.strip():
                        errors.append(
                            f"historical_precedents[{idx}].{str_field} must be a non-empty string"
                        )

                matched_paths = item.get("matched_paths")
                if not isinstance(matched_paths, list) or not matched_paths:
                    errors.append(
                        f"historical_precedents[{idx}].matched_paths must be a non-empty list"
                    )
                else:
                    for mp_idx, mp in enumerate(matched_paths):
                        _, mp_err = validate_target_path(mp)
                        if mp_err:
                            errors.append(
                                f"historical_precedents[{idx}].matched_paths[{mp_idx}]: {mp_err}"
                            )

                tfc = item.get("total_files_changed")
                if not is_strict_int(tfc) or tfc < 0:
                    errors.append(
                        f"historical_precedents[{idx}].total_files_changed must be an integer >= 0"
                    )

                csd = item.get("commit_span_days")
                if csd is not None and (not is_finite_number(csd) or float(csd) < 0.0):
                    errors.append(
                        f"historical_precedents[{idx}].commit_span_days must be null or a finite number >= 0"
                    )

                valid_precedent_items.append(item)

    rationale = estimate.get("dimension_rationale")
    if rationale is not None:
        if not isinstance(rationale, dict):
            errors.append("'dimension_rationale' must be an object when provided")
        else:
            for dim, entry in rationale.items():
                if dim not in DIMENSIONS:
                    warnings.append(f"dimension_rationale contains unknown dimension {dim!r}")
                    continue
                if not isinstance(entry, dict):
                    errors.append(f"dimension_rationale.{dim} must be an object")
                    continue
                cited = entry.get("evidence_ids", [])
                if not isinstance(cited, list):
                    errors.append(f"dimension_rationale.{dim}.evidence_ids must be a list")
                else:
                    for cid in cited:
                        if cid not in evidence_ids:
                            errors.append(f"dimension_rationale.{dim} cites unknown evidence id {cid!r}")
                cited_precedents = entry.get("precedent_ids", [])
                if not isinstance(cited_precedents, list):
                    errors.append(f"dimension_rationale.{dim}.precedent_ids must be a list")
                else:
                    for pid in cited_precedents:
                        if pid not in precedent_ids:
                            errors.append(
                                f"dimension_rationale.{dim} cites unknown precedent id {pid!r}"
                            )

    acceptance = estimate.get("acceptance_criteria")
    if not isinstance(acceptance, list):
        errors.append("'acceptance_criteria' must be a list")
    elif not acceptance:
        warnings.append("acceptance_criteria is empty; discovery is required before commitment")

    has_unknown_dim = isinstance(dimensions, dict) and any(dimensions.get(d) is None for d in DIMENSIONS)
    uncertainty_val = dimensions.get("uncertainty") if isinstance(dimensions, dict) else None
    high_uncertainty = is_strict_int(uncertainty_val) and uncertainty_val >= 4
    missing_ac = not isinstance(acceptance, list) or len(acceptance) == 0
    discovery_recommended = has_unknown_dim or high_uncertainty or computed_size == "XL" or missing_ac
    strengthened_verification = risk in ("high", "critical")

    if estimate.get("synthetic") is True:
        warnings.append("record is marked synthetic=true and is not eligible for real forecasting")

    repo_info = estimate.get("repository")
    if repo_info is not None and not isinstance(repo_info, dict):
        errors.append("'repository' must be an object when provided")

    git_result: dict[str, Any] | None = None
    if repo_path is not None:
        commit = repo_info.get("commit") if isinstance(repo_info, dict) else None
        git_result = verify_git_evidence(
            repo_path,
            commit or "",
            valid_evidence_items,
            precedent_items=valid_precedent_items,
        )
        errors.extend(git_result["errors"])
        warnings.extend(git_result["warnings"])

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "computed": {
            "effort_points": computed_eep,
            "size": computed_size,
            "has_unknown_dimension": has_unknown_dim,
            "discovery_recommended": discovery_recommended,
            "strengthened_verification_required": strengthened_verification,
        },
        "git_verification": git_result,
    }


def empirical_quantile(values: list[float], p: float) -> float:
    """Compute linear-interpolated empirical quantile (R-7) for sorted values."""
    if not values:
        raise ValueError("cannot compute quantile of an empty sequence")
    if not (0.0 <= p <= 1.0):
        raise ValueError(f"probability p must be in [0, 1], got {p}")
    xs = sorted(float(v) for v in values)
    n = len(xs)
    if n == 1:
        return xs[0]
    k = p * (n - 1)
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def pinball_loss(actual: float, predicted: float, tau: float) -> float:
    """Compute quantile pinball loss for a single observation."""
    diff = actual - predicted
    return tau * diff if diff >= 0 else (1.0 - tau) * (-diff)


def load_history(history_path: Path) -> list[dict[str, Any]]:
    """Load JSON Lines history file."""
    records: list[dict[str, Any]] = []
    with history_path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{history_path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"{history_path}:{line_no}: each JSONL record must be an object")
            records.append(obj)
    return records


def _extract_cycle_time_days(record: dict[str, Any]) -> float | None:
    """Return non-negative cycle_time_days from field or timestamps."""
    ct = record.get("cycle_time_days")
    if ct is not None:
        if is_finite_number(ct) and float(ct) >= 0.0:
            return float(ct)
        return None
    started_raw = record.get("started_at")
    completed_raw = record.get("completed_at")
    if started_raw and completed_raw:
        try:
            started_dt = parse_iso_datetime(started_raw, "started_at")
            completed_dt = parse_iso_datetime(completed_raw, "completed_at")
        except ValueError:
            return None
        delta = (completed_dt - started_dt).total_seconds() / 86400.0
        if delta >= 0.0:
            return delta
    return None


def _filter_comparable_records(
    records: list[dict[str, Any]],
    cohort: str,
    as_of: datetime | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Filter history to eligible comparable records in one cohort, tracking exclusions."""
    excluded: dict[str, int] = {
        "other_cohort": 0,
        "synthetic": 0,
        "non_completed": 0,
        "scope_changed": 0,
        "invalid_or_missing_fields": 0,
        "after_as_of": 0,
    }
    eligible: list[dict[str, Any]] = []

    for rec in records:
        if rec.get("cohort") != cohort:
            excluded["other_cohort"] += 1
            continue
        if rec.get("synthetic") is True:
            excluded["synthetic"] += 1
            continue
        if rec.get("status") != "completed":
            excluded["non_completed"] += 1
            continue
        if rec.get("scope_changed") is True:
            excluded["scope_changed"] += 1
            continue

        size = rec.get("size")
        change_id = rec.get("change_id")
        cycle_days = _extract_cycle_time_days(rec)
        if (
            size not in VALID_SIZES
            or not isinstance(change_id, str)
            or not change_id.strip()
            or cycle_days is None
        ):
            excluded["invalid_or_missing_fields"] += 1
            continue

        try:
            estimated_dt = parse_iso_datetime(rec.get("estimated_at"), "estimated_at")
            completed_dt = parse_iso_datetime(rec.get("completed_at"), "completed_at")
        except ValueError:
            excluded["invalid_or_missing_fields"] += 1
            continue

        if completed_dt < estimated_dt:
            excluded["invalid_or_missing_fields"] += 1
            continue

        if as_of is not None and completed_dt > as_of:
            excluded["after_as_of"] += 1
            continue

        eligible.append(
            {
                "change_id": change_id,
                "cohort": cohort,
                "size": size,
                "cycle_time_days": cycle_days,
                "estimated_at": estimated_dt,
                "completed_at": completed_dt,
            }
        )

    return eligible, excluded


def forecast_estimate(
    estimate: dict[str, Any],
    history_records: list[dict[str, Any]],
    planned_start: date,
    min_sample: int = DEFAULT_MIN_SEGMENT_SAMPLE,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Produce a conditional single-item empirical forecast for an estimate."""
    validation = validate_estimate(estimate, repo_path=None)
    if not validation["valid"]:
        return {
            "status": "invalid_estimate",
            "errors": validation["errors"],
            "cohort": estimate.get("cohort"),
            "size": None,
            "p50_days": None,
            "p85_days": None,
            "p50_date": None,
            "p85_date": None,
        }

    computed = validation["computed"]
    size = computed["size"]
    cohort = estimate["cohort"]

    if size is None:
        return {
            "status": "discovery_required",
            "reason": "Estimate has at least one unknown (null) dimension; resolve discovery before forecasting.",
            "cohort": cohort,
            "effort_points": None,
            "size": None,
            "planned_start": planned_start.isoformat(),
            "p50_days": None,
            "p85_days": None,
            "p50_date": None,
            "p85_date": None,
        }

    eligible_cohort, excluded = _filter_comparable_records(history_records, cohort=cohort, as_of=as_of)
    segment_values = [r["cycle_time_days"] for r in eligible_cohort if r["size"] == size]

    base_payload: dict[str, Any] = {
        "estimate_id": estimate["estimate_id"],
        "change_id": estimate["change_id"],
        "cohort": cohort,
        "effort_points": computed["effort_points"],
        "size": size,
        "risk": estimate["risk"],
        "planned_start": planned_start.isoformat(),
        "min_sample_required": min_sample,
        "cohort_eligible_count": len(eligible_cohort),
        "segment_sample_count": len(segment_values),
        "excluded_counts": excluded,
    }

    if len(segment_values) < min_sample:
        base_payload.update(
            {
                "status": "insufficient_history",
                "reason": (
                    f"Only {len(segment_values)} comparable '{size}' records in cohort '{cohort}' "
                    f"(minimum policy threshold: {min_sample})."
                ),
                "p50_days": None,
                "p85_days": None,
                "p50_date": None,
                "p85_date": None,
            }
        )
        return base_payload

    p50_days = empirical_quantile(segment_values, 0.50)
    p85_days = empirical_quantile(segment_values, 0.85)
    p50_date = planned_start + timedelta(days=math.ceil(p50_days))
    p85_date = planned_start + timedelta(days=math.ceil(p85_days))

    base_payload.update(
        {
            "status": "ok",
            "p50_days": round(p50_days, 4),
            "p85_days": round(p85_days, 4),
            "p50_date": p50_date.isoformat(),
            "p85_date": p85_date.isoformat(),
            "caveats": [
                "Conditional on planned_start, approved scope, and comparable cohort delivery conditions.",
                "Single not-yet-started change; calendar days only (no business-day calendar or WIP queue model).",
                "P85 is an empirical historical quantile, not a contractual delivery guarantee.",
            ],
        }
    )
    return base_payload


def _summarize_model_predictions(pairs: list[tuple[float, float, float]]) -> dict[str, float]:
    """Compute coverage, median absolute error, and pinball losses from (actual, q50, q85) tuples."""
    n = len(pairs)
    p50_hits = sum(1 for y, q50, _ in pairs if y <= q50)
    p85_hits = sum(1 for y, _, q85 in pairs if y <= q85)
    abs_errors = [abs(y - q50) for y, q50, _ in pairs]
    pb50 = sum(pinball_loss(y, q50, 0.50) for y, q50, _ in pairs) / n
    pb85 = sum(pinball_loss(y, q85, 0.85) for y, _, q85 in pairs) / n

    return {
        "p50_coverage": round(p50_hits / n, 4),
        "p85_coverage": round(p85_hits / n, 4),
        "median_abs_error": round(empirical_quantile(abs_errors, 0.50), 4),
        "pinball_loss_p50": round(pb50, 4),
        "pinball_loss_p85": round(pb85, 4),
    }


def backtest_history(
    history_records: list[dict[str, Any]],
    cohort: str,
    min_segment_sample: int = DEFAULT_MIN_SEGMENT_SAMPLE,
    min_paired_targets: int = DEFAULT_MIN_PAIRED_TARGETS,
) -> dict[str, Any]:
    """Run strict chronological backtesting comparing EEP segmentation vs unsegmented baseline."""
    eligible, excluded = _filter_comparable_records(history_records, cohort=cohort, as_of=None)
    ordered = sorted(eligible, key=lambda r: (r["estimated_at"], r["completed_at"], r["change_id"]))

    baseline_pairs: list[tuple[float, float, float]] = []
    eep_pairs: list[tuple[float, float, float]] = []
    evaluated_change_ids: list[str] = []

    for target in ordered:
        # Strict anti-leakage: only records COMPLETED at or before target's original estimate timestamp.
        prior_pool = [
            rec
            for rec in ordered
            if rec["change_id"] != target["change_id"] and rec["completed_at"] <= target["estimated_at"]
        ]
        segment_pool = [rec["cycle_time_days"] for rec in prior_pool if rec["size"] == target["size"]]
        if len(segment_pool) < min_segment_sample:
            continue

        baseline_pool = [rec["cycle_time_days"] for rec in prior_pool]
        actual = target["cycle_time_days"]

        baseline_pairs.append(
            (actual, empirical_quantile(baseline_pool, 0.50), empirical_quantile(baseline_pool, 0.85))
        )
        eep_pairs.append(
            (actual, empirical_quantile(segment_pool, 0.50), empirical_quantile(segment_pool, 0.85))
        )
        evaluated_change_ids.append(target["change_id"])

    paired_count = len(evaluated_change_ids)
    sufficient_sample = paired_count >= min_paired_targets

    if paired_count == 0:
        return {
            "cohort": cohort,
            "total_records": len(history_records),
            "eligible_records": len(eligible),
            "excluded_counts": excluded,
            "min_segment_sample": min_segment_sample,
            "min_paired_targets": min_paired_targets,
            "paired_targets_count": 0,
            "sufficient_sample": False,
            "baseline": None,
            "eep": None,
            "comparison": None,
            "verdict": "insufficient_data",
        }

    baseline_metrics = _summarize_model_predictions(baseline_pairs)
    eep_metrics = _summarize_model_predictions(eep_pairs)
    comparison = {
        "median_abs_error_delta": round(
            eep_metrics["median_abs_error"] - baseline_metrics["median_abs_error"], 4
        ),
        "pinball_loss_p50_delta": round(
            eep_metrics["pinball_loss_p50"] - baseline_metrics["pinball_loss_p50"], 4
        ),
        "pinball_loss_p85_delta": round(
            eep_metrics["pinball_loss_p85"] - baseline_metrics["pinball_loss_p85"], 4
        ),
        "p85_calibration_error_baseline": round(abs(baseline_metrics["p85_coverage"] - 0.85), 4),
        "p85_calibration_error_eep": round(abs(eep_metrics["p85_coverage"] - 0.85), 4),
    }

    if not sufficient_sample:
        verdict = "insufficient_data"
    elif (
        comparison["pinball_loss_p85_delta"] < 0
        and comparison["median_abs_error_delta"] <= 0
    ):
        verdict = "eep_outperforms_baseline"
    else:
        verdict = "baseline_preferred_or_inconclusive"

    return {
        "cohort": cohort,
        "total_records": len(history_records),
        "eligible_records": len(eligible),
        "excluded_counts": excluded,
        "min_segment_sample": min_segment_sample,
        "min_paired_targets": min_paired_targets,
        "paired_targets_count": paired_count,
        "sufficient_sample": sufficient_sample,
        "baseline": baseline_metrics,
        "eep": eep_metrics,
        "comparison": comparison,
        "verdict": verdict,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="estimate.py",
        description="Deterministic validator, forecaster, and backtester for Engineering Effort Estimator.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    val_p = subparsers.add_parser("validate", help="Validate estimate JSON and optional Git evidence.")
    val_p.add_argument("estimate_file", type=Path, help="Path to estimate JSON file.")
    val_p.add_argument("--repo", type=Path, default=None, help="Optional Git repository path to verify evidence.")

    fc_p = subparsers.add_parser("forecast", help="Compute empirical P50/P85 forecast from cohort history.")
    fc_p.add_argument("estimate_file", type=Path, help="Path to estimate JSON file.")
    fc_p.add_argument("history_file", type=Path, help="Path to history JSONL file.")
    fc_p.add_argument("--planned-start", required=True, help="Planned start date (YYYY-MM-DD).")
    fc_p.add_argument(
        "--min-sample",
        type=int,
        default=DEFAULT_MIN_SEGMENT_SAMPLE,
        help=f"Minimum comparable records in target size segment (default: {DEFAULT_MIN_SEGMENT_SAMPLE}).",
    )
    fc_p.add_argument(
        "--as-of",
        default=None,
        help="Optional ISO-8601 cutoff timestamp; excludes records completed after this instant.",
    )

    bt_p = subparsers.add_parser("backtest", help="Run chronological backtest against unsegmented cohort baseline.")
    bt_p.add_argument("history_file", type=Path, help="Path to history JSONL file.")
    bt_p.add_argument("--cohort", required=True, help="Cohort identifier to evaluate.")
    bt_p.add_argument(
        "--min-segment-sample",
        type=int,
        default=DEFAULT_MIN_SEGMENT_SAMPLE,
        help=f"Minimum prior records in target size segment (default: {DEFAULT_MIN_SEGMENT_SAMPLE}).",
    )
    bt_p.add_argument(
        "--min-paired-targets",
        type=int,
        default=DEFAULT_MIN_PAIRED_TARGETS,
        help=f"Minimum paired targets for conclusive verdict (default: {DEFAULT_MIN_PAIRED_TARGETS}).",
    )

    pr_p = subparsers.add_parser(
        "precedents",
        help="Mine historical Git precedents, co-changed files, and hotspots for target paths.",
    )
    pr_p.add_argument("--repo", type=Path, required=True, help="Git repository path to inspect.")
    pr_p.add_argument(
        "--paths",
        nargs="+",
        required=True,
        help="One or more repo-relative file or directory paths.",
    )
    pr_p.add_argument("--commit", default="HEAD", help="Baseline commit reference (default: HEAD).")
    pr_p.add_argument(
        "--max-commits",
        type=int,
        default=DEFAULT_MAX_COMMITS,
        help=f"Maximum first-parent commits to inspect (1..{MAX_ALLOWED_COMMITS}, default: {DEFAULT_MAX_COMMITS}).",
    )
    pr_p.add_argument(
        "--since-days",
        type=int,
        default=DEFAULT_SINCE_DAYS,
        help=f"Lookback window in days relative to commit date (default: {DEFAULT_SINCE_DAYS}).",
    )
    pr_p.add_argument(
        "--top-precedents",
        type=int,
        default=DEFAULT_TOP_PRECEDENTS,
        help=f"Maximum precedent units to return (default: {DEFAULT_TOP_PRECEDENTS}).",
    )
    pr_p.add_argument(
        "--top-cochanges",
        type=int,
        default=DEFAULT_TOP_COCHANGES,
        help=f"Maximum co-changed files to return (default: {DEFAULT_TOP_COCHANGES}).",
    )
    pr_p.add_argument(
        "--min-cochange-ratio",
        type=float,
        default=DEFAULT_MIN_COCHANGE_RATIO,
        help=f"Minimum co-change ratio in [0.0, 1.0] (default: {DEFAULT_MIN_COCHANGE_RATIO}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            estimate = json.loads(args.estimate_file.read_text(encoding="utf-8"))
            result = validate_estimate(estimate, repo_path=args.repo)
            print(json.dumps(result, indent=2, sort_keys=False))
            return 0 if result["valid"] else 1

        if args.command == "forecast":
            estimate = json.loads(args.estimate_file.read_text(encoding="utf-8"))
            history = load_history(args.history_file)
            planned = parse_iso_date(args.planned_start)
            as_of_dt = parse_iso_datetime(args.as_of, "as_of") if args.as_of else None
            result = forecast_estimate(
                estimate,
                history,
                planned_start=planned,
                min_sample=args.min_sample,
                as_of=as_of_dt,
            )
            print(json.dumps(result, indent=2, sort_keys=False))
            return 0 if result["status"] != "invalid_estimate" else 1

        if args.command == "backtest":
            history = load_history(args.history_file)
            result = backtest_history(
                history,
                cohort=args.cohort,
                min_segment_sample=args.min_segment_sample,
                min_paired_targets=args.min_paired_targets,
            )
            print(json.dumps(result, indent=2, sort_keys=False))
            return 0

        if args.command == "precedents":
            result = mine_git_precedents(
                repo_path=args.repo,
                target_paths=args.paths,
                commit=args.commit,
                max_commits=args.max_commits,
                since_days=args.since_days,
                top_precedents=args.top_precedents,
                top_cochanges=args.top_cochanges,
                min_cochange_ratio=args.min_cochange_ratio,
            )
            print(json.dumps(result, indent=2, sort_keys=False))
            return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
