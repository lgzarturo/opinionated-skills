# Implementation and Migration Roadmap

`opinionated-skills` evolves incrementally. Directories, CI workflows, and new skills are added only when their corresponding phase delivers real, verifiable value.

## Delivery Phases

| Phase | Target Tag | Focus | Key Deliverables |
| --- | --- | --- | --- |
| **Phase 1 — Foundation** | `v0.1.0` | Repository identity, standards, and reference skill | Core docs (`README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/*`), static validator (`tools/validate_skills.py`), and `engineering-effort-estimator` (`0.1.0`, `experimental`) with deterministic scripts and unit tests. |
| **Phase 2 — Consolidation** | `v0.2.0` | Migrate existing high-use skills | Inventory, audit, normalize, and migrate existing security, SEO, and web audit skills into self-contained `skills/<skill-name>/` packages; introduce `templates/` once common patterns are confirmed across multiple skills. |
| **Phase 3 — Quality Gates** | `v0.3.0` | Automated CI validation | Add `.github/workflows/` running static spec checks, self-containment checks, security checks, and unit tests on every pull request and release tag. |
| **Phase 4 — Evaluation** | `v0.4.0` | Behavioral and cross-agent evals | Introduce `evals/<skill-name>/` with frozen benchmark tasks, cross-agent reproducibility protocols, and empirical comparison reports against baselines. |
| **Phase 5 — Open Source Ecosystem** | `v1.0.0` | Transparent maturity and community adoption | Publish evaluation results, stabilize mature skills (`preview` → `stable`), streamline external contributions, and maintain reproducible tagged catalog releases. |

## Proposed Future Catalog (Non-Inventory)

The list below outlines logical categories for future growth. It is a **proposed taxonomy**, not an inventory of currently implemented skills. Skills are added only when real methodologies and verification mechanisms exist.

- **Software Engineering (`engineering`)**
  - `engineering-effort-estimator` *(active — `0.1.0`, `experimental`)*
  - `architecture-review`
  - `code-quality-audit`
  - `technical-debt-assessment`
- **Security (`security`)**
  - `device-exposure-audit` *(active — `0.1.0`, `experimental`)*
  - `security-audit`
  - `dependency-security-audit`
  - `agent-security-audit`
  - `threat-modeling`
- **Web & Digital Marketing (`web-marketing`)**
  - `seo-audit`
  - `web-audit`
  - `accessibility-audit`
  - `web-performance-audit`
  - `analytics-audit`
- **Product & Data (`product-data`)**
  - `product-validation`
  - `competitive-analysis`
  - `experiment-design`
  - `data-quality-audit`
- **AI Engineering (`ai-engineering`)**
  - `agent-evaluation`
  - `context-optimization`
  - `harness-audit`
  - `model-benchmark`

## Existing Skill Migration Protocol (Phase 2)

When migrating an existing skill (starting with security, SEO, and web audit skills) into `opinionated-skills`, follow this checklist:

1. **Audit scope and dependencies:** Confirm the skill solves a recurring engineering or audit problem and list any external prompts, scripts, or tool assumptions.
2. **Isolate into `skills/<skill-name>/`:** Move all required references, assets, and scripts inside the skill directory so it runs standalone with zero external file references.
3. **Standardize frontmatter:** Apply standard Agent Skills top-level fields (`name`, `description`, `license`, `compatibility`, `metadata`) with `maturity: experimental` and `version: "0.1.0"`.
4. **Normalize language:** Translate all internal instructions, references, scripts, and tests to English, while preserving language-agnostic user replies.
5. **Extract deterministic logic:** Move parsing, validation, scoring, or file checks into stdlib scripts under `scripts/` with deterministic unit tests under `tests/`.
6. **Verify and register:** Run `python tools/validate_skills.py` and the skill's unit tests, then register the skill in `README.md`, `AGENTS.md`, and `CHANGELOG.md`.
