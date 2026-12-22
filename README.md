# Opinionated Agent Skills

> Opinionated by design. Agnostic by architecture. Verifiable by evidence.

A public monorepo for centralizing, maintaining, evaluating, and distributing independent, opinionated AI agent skills following the open [Agent Skills Specification](https://agentskills.io/specification).

Unlike generic prompt collections, Opinionated Agent Skills packages structured methodologies, explicit constraints, progressive-disclosure references, deterministic scripts, and verifiable outputs. Each skill is self-contained, independently installable, and designed to work across compatible AI agents and models without lock-in.

## Principles

| Principle | Application |
| --- | --- |
| **Agent-agnostic** | Independent of Claude Code, Codex, Gemini, OpenCode, or any single model or harness. |
| **Self-contained** | Installable and executable without depending on other skills or files outside its own directory. |
| **Evidence-driven** | Conclusions backed by traceable repository data, citations, and explicit assumptions. |
| **Deterministic-first** | Use testable scripts whenever a task does not require probabilistic reasoning. |
| **Progressive disclosure** | Load detailed references and assets only when the workflow needs them. |
| **Secure by default** | Least-privilege execution, no secret access, and human approval for critical actions. |
| **Verifiable outputs** | Structured outputs with explicit validation rules and acceptance criteria. |
| **Composable** | Integrates cleanly with external workflows without mandatory coupling. |
| **Human-in-the-loop** | Keeps high-impact technical and business decisions under human control. |

See [docs/principles.md](docs/principles.md) for the full design rationale and architectural constraints.

## Installation and Distribution

Skills can be discovered and installed directly from this repository using the open `skills` CLI without a custom installer, npm package, or MCP server.

### List available skills

```sh
npx skills add lgzarturo/opinionated-skills --list
```

### Install Engineering Effort Estimator (EEE)

```sh
npx skills add lgzarturo/opinionated-skills \
  --skill engineering-effort-estimator
```

### Install multiple skills

```sh
npx skills add lgzarturo/opinionated-skills \
  --skill engineering-effort-estimator \
  --skill <another-skill>
```

### Install for specific agents (for example Claude Code and Codex)

```sh
npx skills add lgzarturo/opinionated-skills \
  --skill engineering-effort-estimator \
  -a claude-code \
  -a codex \
  -g
```

### Pin a specific repository release

Once a release tag is published (for example `v0.1.0`), pin it for reproducible installs:

```sh
npx skills add lgzarturo/opinionated-skills@v0.1.0 \
  --skill engineering-effort-estimator
```

For agents without native Agent Skills discovery, copy the target `skills/<skill-name>/` directory into your project or instruct the agent to read its `SKILL.md` directly.

## Skill Catalog

Skills are stored in a flat `skills/<skill-name>/` layout and organized logically via `metadata.category` rather than nested subdirectories.

### Available Now

| Skill | Category | Version | Maturity | Description |
| --- | --- | --- | --- | --- |
| [`device-exposure-audit`](skills/device-exposure-audit/SKILL.md) | `security` | `0.1.0` | `experimental` | Read-only device compromise check for Windows, macOS, and Linux, plus breach and password exposure checks, account review, and login-event correlation. |
| [`engineering-effort-estimator`](skills/engineering-effort-estimator/SKILL.md) | `engineering` | `0.1.0` | `experimental` | Evidence-based engineering effort estimation, scope revision tracking, empirical forecasting, and chronological backtesting. |
| [`mfa-otp-login-audit`](skills/mfa-otp-login-audit/SKILL.md) | `security` | `0.1.0` | `experimental` | Evidence-driven audit of an email/SMS OTP (Twilio Verify + SendGrid) login: no-OTP-on-bad-credentials, pre-OTP authorization, OTP and password lockouts and recovery, session-token safety, provider config, and dependencies. |

Planned categories (`engineering`, `security`, `web-marketing`, `product-data`, `ai-engineering`) and the migration schedule are tracked in [docs/roadmap.md](docs/roadmap.md).

## Repository Structure

Only active directories exist in the repository; future directories (`templates/`, `evals/`, `.github/`) are introduced when their roadmap phase begins.

```text
opinionated-skills/
├── README.md
├── AGENTS.md
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
├── LICENSE
├── docs/
│   ├── principles.md
│   ├── quality-standards.md
│   └── roadmap.md
├── tools/
│   └── validate_skills.py
└── skills/
    ├── device-exposure-audit/
    ├── engineering-effort-estimator/
    └── mfa-otp-login-audit/
```

Every directory under `skills/` is a self-contained distribution unit. Files in `tools/` are strictly for repository maintenance and validation, never runtime dependencies of a skill.

## Quality, Maturity, and Versioning

Quality is enforced across six levels—from static specification checks and security validation to unit tests, behavioral evaluations, cross-agent reproducibility, and empirical validation—separating deterministic code tests (`skills/<name>/tests/`) from behavioral evals (`evals/<name>/`).

| Maturity | Meaning |
| --- | --- |
| `experimental` | Initial methodology and deterministic checks in place; insufficient empirical evidence yet. |
| `preview` | Structural validations and initial behavioral evaluations passed. |
| `stable` | Verified behavior and cross-agent compatibility across defined scenarios. |
| `deprecated` | Superseded or no longer actively maintained. |

The repository uses lightweight two-level versioning without monorepo managers:
- **Repository release tags** (`v0.1.0`, `v0.2.0`) snapshot the catalog.
- **Skill versions** (`metadata.version`, e.g., `0.1.0`) track each skill's methodology and scripts independently.

Read [docs/quality-standards.md](docs/quality-standards.md) for complete criteria.

## Verification Commands

Requires Python 3.10+ and Git (no external Python packages required):

```sh
python tools/validate_skills.py
python -m unittest discover -s skills/engineering-effort-estimator/tests -v
python -m unittest discover -s skills/device-exposure-audit/tests -v
python -m unittest discover -s skills/mfa-otp-login-audit/tests -v
```

## Documentation

- [AGENTS.md](AGENTS.md) — Agent operating instructions and repository invariants.
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution workflow and commit conventions.
- [SECURITY.md](SECURITY.md) — Security model and vulnerability disclosure policy.
- [CHANGELOG.md](CHANGELOG.md) — Repository release history.
- [docs/principles.md](docs/principles.md) — Core design principles and architectural constraints.
- [docs/quality-standards.md](docs/quality-standards.md) — Validation levels, maturity lifecycle, and versioning.
- [docs/roadmap.md](docs/roadmap.md) — Implementation phases and skill migration roadmap.

## License

Released under the [MIT License](LICENSE).
