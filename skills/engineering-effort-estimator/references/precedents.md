# Historical Git Precedents and Co-Change Analysis

Git history provides an **Outside View** grounded in the repository's own delivery patterns. It helps calibrate Engineering Effort Points (EEP) before a cohort has accumulated enough `history.jsonl` records for empirical forecasting.

## Core Boundary: Precedents Are Not Cycle Times

Treat Git metadata as **structural evidence**, never as empirical `cycle_time_days`.

- **Never** import Git timestamps or `commit_span_days` into `history.jsonl`.
- **Never** replace `forecast` or `backtest` quantiles with Git commit spans.
- Always label `commit_span_days` as an indicative proxy.

Why Git timestamps cannot substitute for measured cycle times:

1. **Squash and rebase collapse duration:** A squash-merge turns days or weeks of branch work into a single commit timestamp.
2. **Pre-commit and post-merge blind spots:** Discovery, design, local debugging before the first commit, QA, and deployment are invisible in Git.
3. **Wait-time noise:** A multi-day span between the first branch commit and merge often reflects review queues, blockers, or weekends rather than active engineering effort.
4. **Survivorship bias:** Git retains merged work and hides cancelled changes, abandoned spikes, and scope reductions that `history.jsonl` must preserve.

## Methodological Practices

### 1. Reference Class Forecasting

Instead of scoring dimensions (`1`–`5`) solely against abstract rubric prose, anchor scores with comparable prior changes in the same repository (for example, merges touching the same security filter, API contract, or test harness). Reference classes reduce drift between humans and agents.

### 2. Inside View vs. Outside View

Compare two independent signals:

- **Inside View:** Bottom-up EEP scoring from inspected code, contracts, and acceptance criteria.
- **Outside View:** Historical precedents, co-changed files, and hotspots from `scripts/estimate.py precedents` (plus empirical `forecast` when cohort history meets policy thresholds).

When they diverge—for example, the rubric suggests `S` while recent changes touching the same module modified 12+ files and required follow-up fixes—explain the discrepancy explicitly or revisit scope and `uncertainty`.

### 3. Logical Coupling (Co-Change Discovery)

`cochanged_files` surfaces files outside the proposed `--paths` that frequently changed in the same historical change units (merge commits or standalone commits, excluding bulk changes above 100 files). Review high-ratio co-changes before finalizing `change_scope`, `validation_complexity`, and acceptance criteria; omitted coupled files are a common source of hidden rework.

### 4. Risk Hotspots

`hotspots` tracks `touch_count`, `fix_commit_count` (subjects matching `fix`, `bug`, `hotfix`, or `revert`), and `total_churn_lines` per matched target file. Repeated fixes and high churn are evidence for evaluating `risk`, `validation_complexity`, and `human_supervision`—independent of EEP size.

## Interpreting `scripts/estimate.py precedents`

- **`workflow_style`:** Detected from first-parent `merge_commit_ratio`:
  - `merge_based` (`>= 0.30`): merge diffs (`<P1>..<merge>`) and branch commit spans are generally informative.
  - `mixed` (`0.10–0.30`): some changes preserve branch structure; others are linear/squash.
  - `linear_or_squash` (`< 0.10`): Git does not preserve branch durations; `commit_span_days` is `null` and a warning is emitted.
- **`similarity_score`:** Deterministic F1 score over matched files (precision) and matched target paths (recall). Bulk changes (`> 100` files) are flagged `bulk_change: true`, ranked last, and excluded from co-change and hotspot counts.
- **`historical_precedents` in `estimate.json`:** Optional array linking curated precedent entries (`P01`, `P02`, ...) to `dimension_rationale.<dim>.precedent_ids`. When running `validate --repo`, every precedent commit must exist and be an ancestor of (or equal to) `repository.commit` to prevent fabricated references and future-history leakage.
