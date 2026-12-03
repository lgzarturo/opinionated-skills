# Empirical Forecasting and Chronological Backtesting

EEE separates **sizing** (EEP) from **forecasting** (empirical cycle-time percentiles) and treats the usefulness of EEP segmentation as a testable claim.

## Forecasting Semantics

1. **Deterministic computation only:** Percentiles and dates MUST be computed by `scripts/estimate.py`, never estimated mentally by an LLM.
2. **Single not-yet-started change:** Forecasts apply to a single change conditional on an explicit `--planned-start` date, approved scope, and comparable cohort delivery conditions. They are not multi-item release schedules or contractual guarantees.
3. **Cohort isolation:** Records MUST belong to the exact same `cohort` (same team, workflow, Definition of Done, and comparable delivery conditions). Never fall back automatically to another cohort.
4. **Eligibility filter:** A historical record in `history.jsonl` is eligible for completion-duration modeling only if:
   - `cohort` matches the target cohort
   - `synthetic` is `false` (bundled examples are excluded)
   - `status == "completed"` (cancelled, open, and abandoned items stay in the ledger for transparency and audit, but are excluded from completion-duration percentiles)
   - `scope_changed` is `false` (scope-changed deliveries are not comparable to their frozen pre-start scope)
   - `cycle_time_days` is a valid non-negative finite number (or derivable from valid `started_at` and `completed_at` timestamps)
   - `size` is a valid size bucket (`XS`, `S`, `M`, `L`, `XL`)
5. **Insufficient history policy:** If fewer than `--min-sample` comparable observations exist in the target cohort and size segment (default: `20`, an exploratory policy threshold), return `insufficient_history` with `null` forecasts instead of inventing dates.

## Empirical Quantile Formula

For a sorted list of $n \ge 1$ comparable cycle-time observations $x_0 \le x_1 \le \dots \le x_{n-1}$ and probability $p \in [0, 1]$:

- Let $k = p \cdot (n - 1)$, $lo = \lfloor k \rfloor$, $hi = \lceil k \rceil$.
- $Q(p) = x_{lo} + (x_{hi} - x_{lo}) \cdot (k - lo)$.

Default business forecast outputs:
- **P50 (central forecast):** $Q(0.50)$ — 50% historical empirical coverage.
- **P85 (conservative forecast):** $Q(0.85)$ — 85% historical empirical coverage.
- Projected calendar dates add $\lceil Q(p) \rceil$ calendar days to `--planned-start` (no business-day calendar in `v0.1.0`).

## Chronological Backtesting and Anti-Leakage

Experimental hypothesis:

> Segmenting comparable cohort history by EEP size (`XS`–`XL`) produces better delivery forecasts than using the unsegmented cohort cycle-time history alone.

`scripts/estimate.py backtest` tests this hypothesis chronologically:

1. **Strict anti-leakage cutoff:** For each eligible target change $T$ with baseline timestamp `T.estimated_at`, the historical pool for BOTH models contains ONLY eligible records $H$ in the same `cohort` such that:
   - `H.change_id != T.change_id`
   - `H.completed_at <= T.estimated_at`
   Records completed after $T$ was originally estimated are strictly excluded, preventing future data leakage.
2. **Paired identical targets:** A target $T$ is evaluated if and only if its EEP size segment has at least `--min-segment-sample` eligible pre-estimate records (default: `20`), which guarantees the unsegmented baseline also has at least that many records. Both models are scored on the exact same set of targets.
3. **Minimum paired targets:** Default `--min-paired-targets` is `30` (an exploratory threshold). Below this count, metrics are reported as informational with `verdict: "insufficient_data"`.

### Evaluation Metrics

Computed identically for **Baseline** (all-size cohort) and **EEP** (same-size cohort):

- **P50 Coverage:** Fraction of paired targets where `actual <= predicted_p50` (target calibration: ~0.50).
- **P85 Coverage:** Fraction of paired targets where `actual <= predicted_p85` (target calibration: ~0.85).
- **Median Absolute Error (MAE):** Median of `|actual - predicted_p50|`.
- **Pinball Loss ($\tau \in \{0.50, 0.85\}$):** Mean asymmetric quantile loss:
  $$L_\tau(y, q) = \begin{cases} \tau (y - q) & \text{if } y \ge q \\ (1 - \tau)(q - y) & \text{if } y < q \end{cases}$$

Lower MAE and lower Pinball Loss indicate better predictive performance. If EEP does not outperform the unsegmented baseline on real cohort data, simplify the model or recalibrate the rubric.

## Recording Outcomes Honestly

- Keep `null` for any unmeasured telemetry field (`input_tokens`, `output_tokens`, `human_active_minutes`, etc.)—never fabricate missing measurements.
- Track efficiency and quality metrics (`cycle_time_days`, `human_active_minutes`, `iterations`, `rework_cycles`, `verification_failures`, `acceptance_passed`, `scope_changed`) separately from EEP.
- Never use EEP as an individual contributor productivity target.

## Methodological References

- [Agent Skills Specification](https://agentskills.io/specification) — Portable skill structure and progressive disclosure.
- [The Kanban Guide](https://kanbanguides.org/the-kanban-guide/) — Flow metrics and empirical cycle-time forecasting.
- [METR — Developer Productivity Research](https://metr.org/blog/2026-02-24-uplift-update/) — Evidence on context-dependent AI productivity variance and measurement pitfalls.
- [DORA Research](https://dora.dev/) — Delivery throughput and stability tradeoffs in AI-assisted engineering.
- [OpenSpec](https://openspec.dev/docs/skills) — Optional composition with spec-driven workflows.
