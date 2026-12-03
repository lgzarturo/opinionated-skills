# Quality Standards, Maturity, and Versioning

A valid `SKILL.md` file is necessary, but it is not sufficient to prove that a skill produces reliable engineering outcomes. `opinionated-skills` separates deterministic verification from behavioral and empirical evaluation.

## Six-Level Quality System

| Level | Name | What It Verifies |
| --- | --- | --- |
| 1 | **Static validation** | Frontmatter schema, name/directory parity, length limits, allowed top-level fields, metadata completeness, and self-containment. |
| 2 | **Security validation** | Absence of secrets, safe subprocess/path handling, minimal permissions, and prompt-injection hygiene. |
| 3 | **Unit testing** | Deterministic correctness of executable scripts, edge cases, and data-integrity invariants. |
| 4 | **Behavioral evaluation** | Whether an agent follows the skill workflow and constraints on defined scenarios. |
| 5 | **Cross-agent evaluation** | Reproducibility and agreement across different models, agents, and harnesses on identical frozen inputs. |
| 6 | **Empirical validation** | Whether using the skill measurably improves real outcomes compared to a simpler baseline. |

## Tests vs. Evaluations

Deterministic tests and agent evaluations solve different problems and MUST remain separate:

| Type | Location | Responsibility |
| --- | --- | --- |
| **Unit tests** | `skills/<skill-name>/tests/` | Proves executable scripts behave deterministically and accurately on controlled inputs. |
| **Evaluations** | `evals/<skill-name>/` *(Phase 4)* | Measures agent compliance, usefulness, cross-agent consistency, and empirical predictive/quality gains. |

For example, verifying that `engineering-effort-estimator` computes empirical percentiles accurately and prevents future data leakage is a **unit test**. Verifying that its EEP rubric forecasts delivery better than an unsegmented historical baseline is an **empirical evaluation**.

Passing all unit tests proves code mechanics, not methodological validity.

## Agent Skills Specification Contract

Every skill MUST comply with the [Agent Skills Specification](https://agentskills.io/specification):

### Standard Top-Level Frontmatter Fields

| Field | Required | Rules |
| --- | --- | --- |
| `name` | Yes | 1–64 chars; lowercase letters (`a-z`), digits (`0-9`), and hyphens (`-`) only; no leading/trailing `-` or `--`; must equal the skill directory name. |
| `description` | Yes | Non-empty, max 1024 chars; states what the skill does and when to trigger it. |
| `license` | Recommended | SPDX identifier (e.g., `MIT`). |
| `compatibility` | Recommended | Max 500 chars; states runtime, tool, and access requirements. |
| `metadata` | Recommended | String-to-string key/value map for catalog attributes (no proprietary top-level keys). |
| `allowed-tools` | Optional | Experimental space-separated tool allowlist when required. |

### Required Catalog `metadata` Keys

To avoid introducing non-standard top-level frontmatter fields, repository catalog metadata lives strictly inside `metadata`:

```yaml
metadata:
  author: lgzarturo
  version: "0.1.0"
  category: engineering
  maturity: experimental
```

- `author`: Maintainer handle or organization.
- `version`: Semantic version string (`MAJOR.MINOR.PATCH`).
- `category`: One of `engineering`, `security`, `web-marketing`, `product-data`, `ai-engineering`.
- `maturity`: One of `experimental`, `preview`, `stable`, `deprecated`.

## Maturity Lifecycle

| Maturity | Criteria |
| --- | --- |
| `experimental` | Initial methodology, documentation, static checks, and unit tests exist; insufficient real-world or cross-agent evidence yet. |
| `preview` | Static validation, security checks, unit tests, and initial behavioral evaluations pass on representative scenarios. |
| `stable` | Verified behavior, cross-agent reproducibility, and documented evidence across defined scenarios. |
| `deprecated` | Superseded by another skill or no longer actively maintained; retained with migration guidance. |

Every newly added or freshly migrated skill starts at `experimental`, even when 100% of its unit tests pass.

## Two-Level Versioning

This repository manages versions at two independent levels without monorepo package managers:

| Level | Format | Example | Meaning |
| --- | --- | --- | --- |
| Repository release | Git tag `vX.Y.Z` | `v0.1.0`, `v0.2.0` | Reproducible snapshot of the full catalog for `npx skills add ...@vX.Y.Z`. |
| Individual skill | `metadata.version` | `0.1.0`, `0.3.0` | Independent evolution of a skill's methodology, references, and scripts. |

### Commit Conventions

Use English Conventional Commits scoped to the affected skill or repository concern:

```text
feat(eee): add empirical forecasting
fix(seo-audit): validate canonical URLs
feat(security-audit): add dependency checks
test(eee): prevent future data leakage
docs: define skill quality standards
ci: validate skill metadata
```
