# Engineering Effort Points (EEP) Rubric

EEE estimates the engineering difficulty of delivering a **bounded, verifiable software change**—not how fast an AI model can emit code.

Treat this rubric as an empirical hypothesis to validate against real outcomes, not as an absolute standard.

## Core Separation of Concerns

Keep these concepts distinct rather than collapsing them into one number:

- **Engineering Effort Points (EEP):** Relative integral effort across five engineering dimensions.
- **Risk (`low`, `medium`, `high`, `critical`):** Consequences of an incorrect or insecure change. A small (`XS`/`S`) security change can carry `high` or `critical` risk.
- **Confidence (`low`, `medium`, `high`):** Quality and completeness of repository evidence supporting the scores.
- **Duration (Forecast):** Derived solely from comparable historical cycle times via deterministic scripts—never by multiplying EEP by hours.

## Evidence Inspection Areas

Collect traceable evidence pinned to a specific Git commit across applicable areas:

| Area | Evidence to Inspect |
| --- | --- |
| `architecture` | Modules, services, layer boundaries, and ownership. |
| `implementation` | Functions, classes, state transitions, and business rules. |
| `contracts` | HTTP/RPC endpoints, DTOs, schemas, events, and public interfaces. |
| `persistence` | Entities, migrations, indexes, and data queries. |
| `dependencies` | Internal call sites and external consumers or providers. |
| `security` | Authentication, authorization, secrets boundaries, and data exposure. |
| `verification` | Existing tests, coverage gaps, and regression surfaces. |
| `operations` | Configuration, feature flags, deployment sequencing, and rollback constraints. |
| `uncertainty` | Missing specs, external black boxes, or unverifiable behavior. |

Every non-null score MUST cite at least one evidence ID (`E01`, `E02`, ...) or explicitly state the verified absence of an artifact (for example, missing tests in an inspected directory).

## Five Scoring Dimensions (`1`–`5` or `null`)

If insufficient information exists to score a dimension honestly, record `null`. **Never default an unknown dimension to `1`.**

### 1. Technical Complexity (`technical_complexity`)

Inherent difficulty of logic, algorithms, concurrency, security invariants, or architecture.

| Score | Label | Criteria |
| --- | --- | --- |
| 1 | Trivial | Mechanical change following an established local pattern. |
| 2 | Low | Straightforward business rule or standard framework integration. |
| 3 | Moderate | Non-trivial rules, edge cases, or design tradeoffs within known patterns. |
| 4 | High | Complex state, concurrency, security invariants, or non-standard design. |
| 5 | Very High | Novel architecture, subtle distributed/cryptographic invariants, or deep algorithmic difficulty. |

### 2. Change Scope (`change_scope`)

Surface area of components, modules, contracts, data stores, and consumers affected.

| Score | Label | Criteria |
| --- | --- | --- |
| 1 | Trivial | Single isolated file or local behavior with no contract changes. |
| 2 | Low | Few closely related files inside one module; no breaking contract changes. |
| 3 | Moderate | Multiple modules or internal contracts affected inside one repository/service. |
| 4 | High | Cross-cutting change across layers, migrations, or shared API contracts. |
| 5 | Very High | Systemic change spanning multiple services, schemas, or coordinated rollouts. |

### 3. Validation Complexity (`validation_complexity`)

Difficulty of proving correctness, safety, and non-regression.

| Score | Label | Criteria |
| --- | --- | --- |
| 1 | Trivial | Simple deterministic check or isolated unit test. |
| 2 | Low | Standard unit tests on well-isolated code with existing test harness. |
| 3 | Moderate | Integration tests, contract verification, or meaningful regression checks. |
| 4 | High | Multi-scenario security, migration, compatibility, or stateful verification. |
| 5 | Very High | Critical end-to-end guarantees, staged rollout checks, or hard-to-reproduce environments. |

### 4. Human Supervision (`human_supervision`)

Amount of human judgment, design decisions, domain alignment, and review scrutiny required.

| Score | Label | Criteria |
| --- | --- | --- |
| 1 | Trivial | Routine review with minimal judgment needed. |
| 2 | Low | Standard code review against clear existing conventions. |
| 3 | Moderate | Requires explicit design review, contract approval, or domain clarification. |
| 4 | High | Heavy architectural, security, or cross-team review and sign-off. |
| 5 | Very High | Extensive multi-stakeholder alignment, critical risk sign-off, or iterative steering. |

### 5. Uncertainty (`uncertainty`)

Ambiguity, missing requirements, uninspected dependencies, or unknown technical feasibility.

| Score | Label | Criteria |
| --- | --- | --- |
| 1 | Trivial | Requirements, codebase, and verification criteria are completely clear. |
| 2 | Low | Minor details to confirm; low likelihood of surprising constraints. |
| 3 | Moderate | Meaningful open questions or partially understood dependencies. |
| 4 | High | Major ambiguities, unverified external constraints, or unclear acceptance criteria. |
| 5 | Very High | Feasibility or problem boundaries are largely unknown; exploration required first. |

## EEP Sum and Size Mapping

When all five dimensions are non-null integers (`1`–`5`), `effort_points` is their sum (`5`–`25`):

| Size | EEP Range | Interpretation |
| --- | --- | --- |
| `XS` | `5–7` | Trivial, isolated, and easily verifiable change. |
| `S` | `8–11` | Well-understood and bounded change. |
| `M` | `12–15` | Requires design analysis and solid verification. |
| `L` | `16–20` | Cross-cutting or technically demanding change. |
| `XL` | `21–25` | Requires discovery or decomposition before commitment. |

When any dimension is `null`, both `effort_points` and `size` MUST be `null`, and discovery MUST be recommended.

## Mandatory Gates

1. **Discovery / Decomposition Gate:** Recommend discovery or decomposition before committing to implementation whenever:
   - Any dimension is `null`
   - `uncertainty >= 4`
   - `size == "XL"`
   - Critical acceptance criteria are missing
2. **Risk Gate:** `risk` of `high` or `critical` mandates heightened verification (e.g., security review, migration rollback plan, regression suite) regardless of `size`.
3. **No Hours Conversion:** Never apply a fixed hours-per-point or days-per-point conversion factor.
4. **Immutable Revisions:** When scope or evidence changes, create revision `N + 1` with `supersedes` pointing to the prior `estimate_id` and explicit `revision_notes` explaining what changed and why. Never overwrite `r1`.
