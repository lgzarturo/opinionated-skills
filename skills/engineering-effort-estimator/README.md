# Engineering Effort Estimator (EEE) — v0.1.0

Agent Skills-compatible experimental estimator for AI-assisted software delivery. Instructions and identifiers are in English for portability; agents respond in the user's language unless another output language is requested.

## Install

### Via the open `skills` CLI

```sh
npx skills add lgzarturo/opinionated-skills \
  --skill engineering-effort-estimator
```

### Manual installation

Copy the entire `engineering-effort-estimator` directory into your agent's skill directory (for example `.agents/skills/` or `.claude/skills/`). For agents without native skill discovery, instruct them to read `SKILL.md` and follow its local references.

No global install, API, database, or external Python package is required. Python 3.10+ and Git are required to run validation, forecasting, backtesting, and tests. Do not grant extra permissions automatically.

### Example request

> Use `engineering-effort-estimator` in `estimate` mode. Analyze this repository and the following requirement. Pin the current commit, show code evidence for each score, identify impacted contracts and acceptance checks, and produce a JSON estimate and a business summary in my language. Do not implement the change or invent dates. Use the agreed cohort and report any missing history.

## CLI

Run from inside `skills/engineering-effort-estimator/`:

```sh
python scripts/estimate.py validate assets/estimate.example.json
python -m unittest discover -s tests -v
```

Real project inputs (paths are illustrative):

```sh
python scripts/estimate.py validate /path/to/estimate.json --repo /path/to/repo
python scripts/estimate.py precedents --repo /path/to/repo --paths src/security/ src/api/ServiceRoutes.kt
python scripts/estimate.py forecast /path/to/estimate.json /path/to/history.jsonl --planned-start 2026-12-01
python scripts/estimate.py backtest /path/to/history.jsonl --cohort team-workflow-v1
```

The bundled files under `assets/` are marked `"synthetic": true`, are provisional, and are intentionally excluded from forecast and backtest training data. Do not mix synthetic and real records.

`validate` checks schema structure, rubric math, evidence and precedent references, and (with `--repo`) exact excerpts and precedent ancestry against committed Git history; it cannot prove semantic correctness, complete dependency discovery, or human judgment quality.

`precedents` mines historical Git change units, co-changed files, and hotspots for target paths to support *Outside View* calibration. Any reported `commit_span_days` is an indicative Git proxy only—never import it into `history.jsonl` or treat it as empirical `cycle_time_days`.

## Project Data Layout (Outside the Installed Skill)

Keep project history inside the target repository or team workspace—never inside the installed skill directory. Create only with project approval:

```text
.estimation/
├── estimates/
│   └── <change-id>/
│       ├── r1.json
│       └── r2.json
├── forecasts/
│   └── <estimate-id>.json
├── events.jsonl
└── history.jsonl
```

Freeze the approved pre-start baseline and its forecast. Preserve later revisions (`r2.json`, etc.) with explicit scope deltas, changed scores, and reasons. Record actual start and completion timestamps when they occur rather than guessing from commit timestamps. Scope-changed work, cancellations, and open items remain visible in the ledger but are excluded from the conditional completion-duration model.

## Evaluation Before Adoption

1. Agree on one Definition of Done and cohort identifier. Collect prospective real change records and frozen predictions, keeping unsuccessful, cancelled, and open outcomes visible.
2. Score a small representative sample independently across multiple agents and humans to check reproducibility; resolve disagreements against repository evidence rather than blindly averaging.
3. Run chronological backtesting (`scripts/estimate.py backtest`) comparing size-segmented quantiles against the unsegmented cohort baseline on identical targets across P50/P85 coverage, median absolute error, and pinball loss. The defaults of 20 comparable observations per segment and 30 paired targets are exploratory policy thresholds, not statistical guarantees.
4. Keep the simpler unsegmented baseline if size segmentation does not improve predictions. Track review time, rework, escaped defects, costs, and token consumption separately only when measured. Never use EEP as an individual productivity KPI.

## Limitations

- Maturity is **`experimental`**: no real project history or cross-agent benchmark data was used to calibrate this release.
- Unit tests verify deterministic script mechanics using synthetic fixtures and temporary Git repositories; they do not prove predictive accuracy or cross-agent agreement.
- No multi-item release Monte Carlo simulation, WIP/queue modeling, ongoing-item residual forecast, business-day calendar, dependency scheduling, or automatic agent telemetry ingestion yet.
- Evidence verification checks literal file/line excerpts against Git only.
- Completed-only forecasts can be optimistic under censoring or frequent cancellations.
- A skill provides instructions, not hard sandboxing; permission enforcement depends on the host runtime and human review.

Methodology and references: see [references/rubric.md](references/rubric.md), [references/precedents.md](references/precedents.md), and [references/forecasting.md](references/forecasting.md).
